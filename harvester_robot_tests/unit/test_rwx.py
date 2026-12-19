"""Cluster-free checks for false positives and safe teardown in the RWX suite."""

import copy
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock, create_autospec, patch

from kubernetes import client
from kubernetes.client.rest import ApiException

from network.crd import CRD as NetworkCRD
from rwx.checks import assert_replacement, wait_for
from rwx.config import Config
from rwx.guest import Guest
from rwx.network import RWXNetwork
from rwx.rwx import RWX
from utility.ssh import _exec_guest_command
from volume.volume import Volume
from vm.crd import CRD


LAB = {"RWX_CLUSTER_NETWORK": "lab-data", "RWX_UPLINK": "eno9", "RWX_VLAN_ID": "123"}


class ConfigTest(unittest.TestCase):
    def test_lab_values_are_required(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(ValueError, "Required lab configuration"):
                Config.from_env()

    def test_overrides_and_reservations(self):
        with patch.dict(os.environ, LAB, clear=True):
            config = Config.from_env()
        self.assertEqual(config.setting()["network"]["clusterNetwork"], "lab-data")
        self.assertEqual(config.vlan, 123)
        self.assertFalse(config.setting()["share-storage-network"])

    def test_rejects_conflicting_addresses(self):
        cases = [
            {"RWX_VM_ADDRESS": "192.168.100.33/24"},
            {"RWX_VM_ADDRESS": "192.168.100.16/28"},
            {"RWX_HOST_RANGE": "192.168.100.224/28"},
            {"RWX_EXCLUDE": '["192.168.100.16/28","192.168.100.16/32"]'},
            {"RWX_LAB_CIDRS": "192.168.100.1/255.255.255.0"},
            {"RWX_VLAN_ID": "0"},
        ]
        for overrides in cases:
            with self.subTest(overrides=overrides), patch.dict(
                    os.environ, {**LAB, **overrides}, clear=True):
                with self.assertRaises(ValueError):
                    Config.from_env()


class NetworkConflictTest(unittest.TestCase):
    def setUp(self):
        self.network = object.__new__(RWXNetwork)
        self.network.config = NS(cidr="192.168.100.0/24")
        self.network.core = create_autospec(client.CoreV1Api, instance=True)
        self.network.check_nad_ranges = Mock()
        self.node = client.V1Node(
            spec=client.V1NodeSpec(pod_cidr="10.52.0.0/24",
                                   pod_cid_rs=["10.52.0.0/24", "fd00:52::/64"]),
            status=client.V1NodeStatus(addresses=[
                client.V1NodeAddress(type="InternalIP", address="10.0.10.11")]),
        )
        self.service = client.V1Service(spec=client.V1ServiceSpec(
            cluster_ip="10.53.0.1", cluster_i_ps=["10.53.0.1", "fd00:53::1"]))
        self.network.core.list_service_for_all_namespaces.return_value = client.V1ServiceList(
            items=[self.service,
                   client.V1Service(spec=client.V1ServiceSpec(cluster_ip="None")),
                   client.V1Service(spec=client.V1ServiceSpec(type="ExternalName"))])
        resources = patch("rwx.network.list_cluster_cr", return_value={"items": []})
        resources.start()
        self.addCleanup(resources.stop)

    def test_accepts_dual_stack_and_unassigned_addresses(self):
        unassigned = client.V1Node(spec=client.V1NodeSpec(), status=client.V1NodeStatus())
        self.network.check_conflicts([self.node, unassigned])

    def test_rejects_pod_cidr_conflicts(self):
        specs = [
            client.V1NodeSpec(pod_cidr="192.168.100.0/24"),
            client.V1NodeSpec(pod_cid_rs=["10.52.0.0/24", "192.168.100.0/24"]),
        ]
        for spec in specs:
            with self.subTest(spec=spec.to_dict()):
                self.node.spec = spec
                with self.assertRaisesRegex(AssertionError, "overlaps pod CIDR"):
                    self.network.check_conflicts([self.node])

    def test_rejects_service_ip_conflicts(self):
        specs = [
            client.V1ServiceSpec(cluster_ip="192.168.100.1"),
            client.V1ServiceSpec(cluster_i_ps=["10.53.0.1", "192.168.100.1"]),
        ]
        for spec in specs:
            with self.subTest(spec=spec.to_dict()):
                self.service.spec = spec
                with self.assertRaisesRegex(AssertionError, "overlaps Service address"):
                    self.network.check_conflicts([self.node])


class HostNetworkTest(unittest.TestCase):
    def setUp(self):
        self.network = object.__new__(RWXNetwork)
        with patch.dict(os.environ, LAB, clear=True):
            self.network.config = Config.from_env()
        config = self.network.config
        self.network.nodes = ["node1"]
        self.network.setting = Mock()
        self.network.setting.get.return_value = {
            "metadata": {"annotations": {
                "rwx-network.settings.harvesterhci.io/net-attach-def": "harvester-system/rwx"}},
            "status": {"conditions": [{"type": "hostIPsAssigned", "status": "True"}]},
        }
        # The current chart's CRD and CI artifact expose network.ipv4, without
        # clusterNetwork or vlanID under nodeStatus.
        self.state = {"conditions": [{"type": "ready", "status": "True"}],
                      "mode": "static", "ipFamily": "ipv4",
                      "network": {"ipv4": "192.168.100.240/24"}}
        self.hnc = {
            "spec": {"clusterNetwork": config.cluster_network, "vlanID": config.vlan,
                     "ips": {"node1": "192.168.100.240/24"}},
            "status": {"nodeStatus": {"node1": self.state}},
        }
        ipam = {"type": "whereabouts", "range": config.cidr,
                "exclude": [*config.exclude, config.host_range, config.vip_range]}
        resources = {
            "hostnetworkconfigs": self.hnc,
            "network-attachment-definitions": {"spec": {
                "config": json.dumps({"plugins": [{"ipam": ipam}]})}},
            "settings": {"value": "harvester-system/rwx"},
        }
        read = patch("rwx.network.get_resource",
                     side_effect=lambda group, plural, *args: resources[plural])
        read.start()
        self.addCleanup(read.stop)

    def test_accepts_ready_current_status(self):
        self.network.check_rwx()
        self.assertEqual(self.network.nad, "harvester-system/rwx")

    def test_accepts_ready_legacy_status(self):
        del self.state["network"]
        self.state.update(clusterNetwork=LAB["RWX_CLUSTER_NETWORK"], vlanID=123)
        self.network.check_rwx()

    def test_rejects_unready_or_unapplied_status(self):
        invalid = [
            {},
            {**self.state, "conditions": [{"type": "ready", "status": "False"}]},
            {**self.state, "network": {}},
            {**self.state, "network": {"ipv4": "192.168.100.241/24"}},
            {**self.state, "network": {"ipv4": "192.168.100.240/29"}},
            {"conditions": self.state["conditions"]},
            {"conditions": self.state["conditions"], "clusterNetwork": "other", "vlanID": 123},
        ]
        for state in invalid:
            with self.subTest(state=state):
                self.hnc["status"]["nodeStatus"]["node1"] = state
                with self.assertRaisesRegex(AssertionError, "HNC"):
                    self.network.check_rwx()

    def test_rejects_wrong_network_spec(self):
        for field, value in (("clusterNetwork", "other"), ("vlanID", 456)):
            with self.subTest(field=field), patch.dict(self.hnc["spec"], {field: value}):
                with self.assertRaises(AssertionError):
                    self.network.check_rwx()


class RecoveryTest(unittest.TestCase):
    def test_requires_changed_ip_and_stable_service(self):
        before = {"pod_uid": "old", "pod_ip": "192.168.100.3",
                  "vip": "192.168.100.225", "service_uid": "service"}
        after = {**before, "pod_uid": "new", "pod_ip": "192.168.100.2"}
        assert_replacement(before, after)
        for key in ("pod_uid", "pod_ip"):
            with self.subTest(key=key), self.assertRaises(AssertionError):
                assert_replacement(before, {**after, key: before[key]})
        for key in ("vip", "service_uid"):
            with self.subTest(key=key), self.assertRaises(AssertionError):
                assert_replacement(before, {**after, key: "changed"})

    def test_wait_rejects_late_success(self):
        with patch("rwx.checks.time.monotonic", side_effect=[0, 11, 11]):
            with self.assertRaisesRegex(AssertionError, "deadline"):
                wait_for("recovery", lambda: True, timeout=10)

    def test_wait_does_not_hide_auth_errors(self):
        with self.assertRaises(ApiException):
            wait_for("API", Mock(side_effect=ApiException(status=403)))

    def test_requires_writes_after_endpoint_recovery(self):
        scenario = object.__new__(RWX)
        scenario.checkpoint = 5
        scenario.guest = Mock()
        scenario.guest.progress.return_value = 8
        scenario.remaining_time = Mock(return_value=60)
        scenario.check_replacement = Mock()
        with patch("rwx.rwx.wait_for", side_effect=lambda desc, check, timeout: check()):
            scenario.verify_recovery()
        scenario.guest.check_recovery.assert_called_once_with(8)

    def test_rejects_remounted_guest(self):
        guest = object.__new__(Guest)
        guest.name, guest.vmi_uid, guest.identity = "vm", "vmi", "original"
        guest.read_identity = Mock(return_value="different-mount-id")
        guest.progress_after, guest.check_data = Mock(), Mock()
        with patch("rwx.guest.get_resource", return_value={"metadata": {"uid": "vmi"}}):
            with self.assertRaisesRegex(AssertionError, "remounted"):
                guest.check_recovery(1)
        guest.progress_after.assert_not_called()

    def test_rejects_pod_endpoint_and_stale_slice(self):
        scenario = object.__new__(RWX)
        scenario.volume_name = "volume"
        scenario.config = NS(vip_range="192.168.100.224/28")
        scenario.network = NS(nad="longhorn-system/rwx")
        scenario.core = Mock()
        service = NS(spec=NS(type="LoadBalancer", selector=None,
                             load_balancer_ip="192.168.100.225"),
                     metadata=NS(name="rwx-vip-volume", uid="service"))
        scenario.core.list_namespaced_service.return_value.items = [service]
        pod = NS(metadata=NS(deletion_timestamp=None, uid="pod"),
                 status=NS(conditions=[NS(type="Ready", status="True")]))
        scenario.core.read_namespaced_pod.return_value = pod
        scenario.check_networkfs_state = Mock(return_value={
            "status": {"status": "Ready", "endpoint": "192.168.100.3"}})
        with self.assertRaisesRegex(AssertionError, "!= VIP"):
            scenario.endpoint()
        scenario.check_networkfs_state.return_value["status"]["endpoint"] = "192.168.100.225"
        with patch("rwx.rwx.rwx_ip", return_value="192.168.100.3"), patch(
                "rwx.rwx.client.DiscoveryV1Api") as discovery:
            discovery.return_value.list_namespaced_endpoint_slice.return_value.items = [
                NS(endpoints=[NS(conditions=NS(ready=True), addresses=["192.168.100.2"])])]
            with self.assertRaisesRegex(AssertionError, "stale addresses"):
                scenario.endpoint()


class CleanupTest(unittest.TestCase):
    def test_reuses_existing_network_without_owning_it(self):
        network = object.__new__(RWXNetwork)
        network.config = NS(cluster_network="lab-data", uplink="eno9", vlan=123)
        network.name, network.cleanups = "suite", []
        network.network = create_autospec(NetworkCRD, instance=True)
        network.network.list_cluster_networks.return_value = [{"metadata": {"name": "lab-data"}}]
        config = {"metadata": {"name": "existing"}, "spec": {
            "clusterNetwork": "lab-data", "uplink": {"nics": ["eno9"]}}}
        network.network.list_vlan_configs.return_value = [config]
        network.prepare_uplink()
        self.assertEqual(network.cleanups, [])
        network.network.create_vlan_config.assert_not_called()
        config["spec"]["uplink"]["nics"] = ["eno2"]
        with self.assertRaisesRegex(AssertionError, "conflicts"):
            network.prepare_uplink()

    def test_deletes_owned_network_with_wait(self):
        network = object.__new__(RWXNetwork)
        network.config = NS(cluster_network="lab-data", uplink="eno9", vlan=123)
        network.name, network.cleanups = "suite", []
        network.network = create_autospec(NetworkCRD, instance=True)
        network.network.list_cluster_networks.return_value = []
        network.network.list_vlan_configs.return_value = []
        with patch("rwx.network.get_resource", side_effect=ApiException(status=404)):
            network.prepare_uplink()
        network.cleanup()
        network.network.delete_vlan_config.assert_called_once_with("suite", wait=True)
        network.network.delete_cluster_network.assert_called_once_with("lab-data", wait=True)

    def test_shortens_only_owned_network_and_preserves_lab_vlan(self):
        for vlan in (1, 4094):
            with self.subTest(vlan=vlan):
                network = object.__new__(RWXNetwork)
                with patch.dict(os.environ, {**LAB, "RWX_CLUSTER_NETWORK": "cluster-vlan",
                                             "RWX_VLAN_ID": str(vlan)}, clear=True):
                    network.config = Config.from_env()
                network.name, network.cleanups = "suite", []
                network.network = create_autospec(NetworkCRD, instance=True)
                network.network.list_cluster_networks.return_value = []
                network.network.list_vlan_configs.return_value = []
                with patch("rwx.network.get_resource", side_effect=ApiException(status=404)):
                    network.prepare_uplink()
                cn = network.config.cluster_network
                self.assertNotEqual(cn, "cluster-vlan")
                self.assertLessEqual(len(f"{cn}-br.{vlan}"), 15)
                self.assertEqual(network.config.setting()["network"]["clusterNetwork"], cn)
                self.assertEqual(network.config.setting()["network"]["vlan"], vlan)
                network.network.create_vlan_config.assert_called_once_with("suite", cn, "eno9")
                network.cleanup()
                network.network.delete_vlan_config.assert_called_once_with("suite", wait=True)
                network.network.delete_cluster_network.assert_called_once_with(cn, wait=True)

    def test_rejects_existing_long_network_or_short_name_collision(self):
        for existing in ("cluster-vlan", "cluster-vl"):
            with self.subTest(existing=existing):
                network = object.__new__(RWXNetwork)
                network.config = NS(cluster_network="cluster-vlan", uplink="eno9", vlan=1)
                network.name, network.cleanups = "suite", []
                network.network = create_autospec(NetworkCRD, instance=True)
                network.network.list_cluster_networks.return_value = [
                    {"metadata": {"name": existing}}]
                network.network.list_vlan_configs.return_value = []
                with self.assertRaisesRegex(AssertionError, "[Ee]xist"):
                    network.prepare_uplink()
                self.assertEqual(network.cleanups, [])
                network.network.create_cluster_network.assert_not_called()
                network.network.create_vlan_config.assert_not_called()

    def test_rejects_short_network_on_owned_uplink(self):
        network = object.__new__(RWXNetwork)
        network.config = NS(cluster_network="cluster-vlan", uplink="eno9", vlan=1)
        network.name, network.cleanups = "suite", []
        network.network = create_autospec(NetworkCRD, instance=True)
        network.network.list_cluster_networks.return_value = []
        config = {"metadata": {"name": "existing"}, "spec": {
            "clusterNetwork": "other", "uplink": {"nics": ["eno9"]}}}
        network.network.list_vlan_configs.return_value = [config]
        with self.assertRaisesRegex(AssertionError, "Uplink eno9 belongs to other"):
            network.prepare_uplink()
        self.assertEqual(network.cleanups, [])
        network.network.create_cluster_network.assert_not_called()
        network.network.create_vlan_config.assert_not_called()

    def test_deletes_pvc_before_it_has_a_volume(self):
        scenario = object.__new__(RWX)
        scenario.name, scenario.volume_name = "suite", None
        scenario.core = Mock()
        scenario.core.read_namespaced_persistent_volume_claim.return_value = NS(
            spec=NS(volume_name=None))
        scenario.volume = create_autospec(Volume, instance=True)
        scenario.delete_volume()
        scenario.volume.delete.assert_called_once_with("suite", wait=True)

    def test_failed_restore_keeps_physical_network(self):
        network = object.__new__(RWXNetwork)
        delete_uplink = Mock()
        for error in (AssertionError("not restored"), ApiException(status=500)):
            network.cleanups = [("delete VLAN config", delete_uplink),
                                ("restore rwx-network", Mock(side_effect=error))]
            with self.assertRaises(AssertionError):
                network.cleanup()
        delete_uplink.assert_not_called()

    def test_reports_cleanup_errors_and_retains_network(self):
        scenario = object.__new__(RWX)
        scenario.guest, scenario.network = Mock(), Mock()
        scenario.guest.cleanup.side_effect = AssertionError("VM remains")
        delete_volume = Mock(side_effect=AssertionError("PVC remains"))
        scenario.cleanups = [("delete volume", delete_volume)]
        with self.assertRaisesRegex(AssertionError, "VM remains.*\n.*PVC remains"):
            scenario.cleanup()
        delete_volume.assert_called_once()
        scenario.network.cleanup.assert_not_called()


class DiagnosticsTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.scenario = object.__new__(RWX)
        self.scenario.output = Path(temporary.name)
        self.scenario.name = "suite"
        self.scenario.cleanups = []
        self.scenario.config = NS(vm_address="192.168.100.16/24")
        self.scenario.volume_name = "volume"
        self.scenario.before = {"vip": "192.168.100.224", "pod_ip": "192.168.100.5"}
        self.scenario.network = NS(nad="harvester-system/rwx")
        self.scenario.core = Mock()
        self.scenario.custom = Mock()
        self.scenario.custom.get_namespaced_custom_object.return_value = {
            "status": {"nodeName": "node2"}}
        self.scenario.core.list_namespaced_service.return_value.items = [
            NS(metadata=NS(annotations={"kube-vip.io/vipHost": "node1"}))]
        self.scenario.guest = Mock()
        self.scenario.guest.diagnostics.return_value = "guest evidence"
        probe = patch("rwx.rwx.NodeProbe")
        self.probe = probe.start().return_value
        self.addCleanup(probe.stop)

    def test_probes_current_backend_after_replacement(self):
        networks = [{"name": "harvester-system/rwx", "ips": ["192.168.100.3"]}]
        self.scenario.core.read_namespaced_pod.return_value = NS(
            spec=NS(node_name="node3"), metadata=NS(
                name="share-manager-volume",
                annotations={"k8s.v1.cni.cncf.io/network-status": json.dumps(networks)}))
        events = []
        self.probe.start.side_effect = lambda *args: events.append("capture")
        self.scenario.guest.diagnostics.side_effect = lambda *args: events.append("guest") or "ok"
        self.probe.finish.side_effect = lambda: events.append("finish")
        with patch("rwx.rwx.subprocess.run", return_value=NS(
                stdout="routes", stderr="", returncode=0)):
            self.scenario.save_guest_diagnostics()
        self.assertEqual(events, ["capture", "guest", "finish"])
        self.probe.start.assert_called_once_with(
            {"node1", "node2", "node3"},
            ["192.168.100.224", "192.168.100.3", "192.168.100.16"])
        self.assertEqual(self.scenario.cleanups[-1][1], self.probe.cleanup)
        self.scenario.guest.diagnostics.assert_called_once_with({
            "vip": "192.168.100.224", "share-manager": "192.168.100.3"})

    def test_collection_failures_keep_available_evidence(self):
        self.scenario.core.list_pod_for_all_namespaces.side_effect = TimeoutError("API timeout")
        self.scenario.core.read_namespaced_pod.side_effect = ApiException(status=404)
        self.scenario.guest.diagnostics.side_effect = TimeoutError("SSH timeout")
        self.probe.start.side_effect = TimeoutError("capture API timeout")
        timeout = subprocess.TimeoutExpired("kubectl", 30, output=b"partial log\n")
        with patch("rwx.rwx.subprocess.run", side_effect=timeout):
            self.scenario.diagnostics()
        output = self.scenario.output
        self.assertIn("partial log", (output / "share-manager.txt").read_text())
        self.assertIn("timed out after 30s", (output / "announcer.txt").read_text())
        self.assertIn("API timeout", (output / "network-log-discovery.txt").read_text())
        guest = (output / "guest-io.txt").read_text()
        self.assertIn("Share Manager lookup failed", guest)
        self.assertIn("SSH timeout", guest)
        self.assertIn("capture API timeout", guest)
        self.probe.finish.assert_called_once()
        self.scenario.guest.diagnostics.assert_called_once_with({
            "vip": "192.168.100.224", "share-manager": "192.168.100.5"})


class GuestStartupTest(unittest.TestCase):
    def test_waits_for_ssh_and_cloud_init(self):
        guest = object.__new__(Guest)
        guest.run = Mock(side_effect=[
            TimeoutError("Error reading SSH protocol banner"),
            '{"status": "running"}',
            '{"status": "done"}',
        ])
        with patch("rwx.checks.time.monotonic", side_effect=[0, 30, 36, 39]), patch(
                "rwx.checks.time.sleep"):
            wait_for("guest cloud-init", guest.check_cloudinit)
        self.assertEqual(guest.run.call_count, 3)

    def test_stops_at_boot_deadline(self):
        guest = object.__new__(Guest)
        guest.run = Mock(side_effect=TimeoutError("Error reading SSH protocol banner"))
        with patch("rwx.checks.time.monotonic", side_effect=[0, 30, 600]), patch(
                "rwx.checks.time.sleep"):
            with self.assertRaisesRegex(AssertionError,
                                        "Timed out waiting for guest cloud-init:.*SSH"):
                wait_for("guest cloud-init", guest.check_cloudinit)
        self.assertEqual(guest.run.call_count, 2)


class GuestCommandTest(unittest.TestCase):
    def test_checks_status_and_drains_both_streams(self):
        for code in (0, 7):
            ssh, channel = Mock(), Mock()
            ssh.exec_command.return_value = (None, NS(channel=channel), None)
            channel.recv_ready.side_effect = [True, False]
            channel.recv_stderr_ready.side_effect = [True, False]
            channel.recv.return_value, channel.recv_stderr.return_value = b"out", b"err"
            channel.recv_exit_status.return_value = code
            if code:
                with self.assertRaisesRegex(AssertionError, "exited 7.*\nouterr"):
                    _exec_guest_command(ssh, "write", check=True, timeout=10)
            else:
                self.assertEqual(_exec_guest_command(ssh, "write", check=True, timeout=10),
                                 "outerr")
            channel.close.assert_called_once()

    def test_bounds_hung_guest_command(self):
        ssh, channel = Mock(), Mock()
        ssh.exec_command.return_value = (None, NS(channel=channel), None)
        with patch("utility.ssh.time.monotonic", side_effect=[0, 11]):
            with self.assertRaises(TimeoutError):
                _exec_guest_command(ssh, "blocked NFS", check=True, timeout=10)
        channel.close.assert_called_once()


class VMNetworkTest(unittest.TestCase):
    def manifest(self, **kwargs):
        vm = object.__new__(CRD)
        vm.obj_api = Mock()
        vm.obj_api.get_namespaced_custom_object.return_value = {
            "status": {"storageClassName": "image-sc"}}
        with patch("vm.crd.create_cr") as create, patch("vm.crd.logging"):
            vm._create_virtual_machine("vm", "image", 1, "2Gi", "default", **kwargs)
        return create.call_args.kwargs["body"]["spec"]["template"]["spec"]

    def test_default_and_second_nic(self):
        default = self.manifest()
        options = {"pod_mac_address": "02:00:00:00:00:01", "network_data": "version: 2",
                   "extra_networks": [{"name": "rwx", "network_name": "default/suite",
                                       "mac_address": "02:00:00:00:00:02"}]}
        extra = self.manifest(**options)
        self.assertEqual(default["networks"], [{"name": "default", "pod": {}}])
        self.assertEqual(extra["networks"][0], default["networks"][0])
        self.assertEqual(extra["networks"][1]["multus"]["networkName"], "default/suite")
        interfaces = extra["domain"]["devices"]["interfaces"]
        self.assertIn("masquerade", interfaces[0])
        self.assertIn("bridge", interfaces[1])
        self.assertEqual(interfaces[1]["macAddress"], "02:00:00:00:00:02")
        self.assertEqual(extra["volumes"][-1]["cloudInitNoCloud"]["networkData"], "version: 2")
        for name in ("default", "rwx"):
            bad = copy.deepcopy(options)
            bad["extra_networks"].append({"name": name, "network_name": "default/other"})
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "Duplicate"):
                self.manifest(**bad)


if __name__ == "__main__":
    unittest.main()
