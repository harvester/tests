"""Prepare and restore the RWX network without taking ownership of lab resources."""

import ipaddress
import json

from kubernetes import client
from kubernetes.client.rest import ApiException

from crd import list_cluster_cr, list_cr
from network.crd import CRD as NetworkCRD
from setting.setting import Setting
from utility.utility import logging
from rwx.checks import (
    HARVESTER, NETWORK, LONGHORN, SYSTEM, LH_SYSTEM,
    absent, condition_ready, get_resource, wait_for,
)


class RWXNetwork:
    def __init__(self, config, name):
        self.config = config
        self.name = name
        self.network = NetworkCRD()
        self.setting = Setting()
        self.core = client.CoreV1Api()
        self.cleanups = []
        self.nodes = []
        self.nad = None

    def prepare(self):
        self.preflight()
        self.prepare_uplink()
        self.network.wait_for_cluster_network_ready(self.config.cluster_network, 600)
        wait_for("VLAN readiness on all nodes", self.check_vlan)
        self.cleanups.append(("restore rwx-network", self.restore_setting))
        self.setting.update("rwx-network", json.dumps(self.config.setting()))
        wait_for("RWX host addresses and NAD", self.check_rwx)
        absent(lambda: get_resource("k8s.cni.cncf.io", "network-attachment-definitions",
                                    self.name, "default", "v1"))
        self.cleanups.append(("delete VM network", lambda: self.network.delete_vlan_network(
            self.name, wait=True)))
        self.network.create_vlan_network(
            self.name, self.config.vlan, self.config.cluster_network,
        )

    def preflight(self):
        current = self.setting.get("rwx-network")
        self.original_value = current.get("value")
        effective = json.loads(current.get("value") or current.get("default") or "{}")
        assert not any(effective.get(key) for key in (
            "network", "share-storage-network", "hostIPRange", "vipRange",
        )), "rwx-network is already in use; run on a disposable cluster"
        absent(lambda: get_resource(NETWORK, "hostnetworkconfigs", "rwx-network"))
        lh_setting = get_resource(
            LONGHORN, "settings", "endpoint-network-for-rwx-volume", LH_SYSTEM, "v1beta2")
        assert not lh_setting.get("value"), "Longhorn already has an RWX endpoint network"
        volumes = list_cr(LONGHORN, "v1beta2", LH_SYSTEM, "volumes")["items"]
        active = [v["metadata"]["name"] for v in volumes
                  if v.get("spec", {}).get("accessMode") == "rwx"
                  and not v["spec"].get("migratable", False)]
        assert not active, f"Existing non-migratable RWX volumes: {active}"
        # Check these APIs up front rather than discovering a stale golden image
        # after changing the cluster-wide setting.
        list_cr(HARVESTER, "v1beta1", SYSTEM, "networkfilesystems")
        nodes = self.core.list_node().items
        self.nodes = [n.metadata.name for n in nodes if not n.metadata.deletion_timestamp
                      and "node-role.harvesterhci.io/witness" not in (n.metadata.labels or {})]
        assert self.nodes, "No eligible Harvester nodes"
        assert len(self.nodes) <= ipaddress.ip_network(self.config.host_range).num_addresses - 2, (
            "RWX_HOST_RANGE is too small for the cluster")
        self.check_conflicts(nodes)
        daemonsets = client.AppsV1Api().list_namespaced_daemon_set(SYSTEM).items
        managers = [ds for ds in daemonsets if "networkfs-manager" in ds.metadata.name]
        assert len(managers) == 1, "NetworkFS Manager DaemonSet is missing"
        status = managers[0].status
        assert status.desired_number_scheduled and (
            status.number_ready == status.desired_number_scheduled
        ), "NetworkFS Manager is not ready on all target nodes"

    def check_conflicts(self, nodes):
        subnet = ipaddress.ip_network(self.config.cidr)
        for node in nodes:
            for cidr in node.spec.pod_cid_rs or [node.spec.pod_cidr]:
                if not cidr:
                    continue
                assert not subnet.overlaps(ipaddress.ip_network(cidr)), (
                    f"RWX subnet overlaps pod CIDR {cidr}")
            for address in node.status.addresses or []:
                if address.type in ("InternalIP", "ExternalIP"):
                    assert ipaddress.ip_address(address.address) not in subnet, (
                        f"RWX subnet overlaps node address {address.address}")
        for service in self.core.list_service_for_all_namespaces().items:
            for address in service.spec.cluster_i_ps or [service.spec.cluster_ip]:
                if not address or address == "None":
                    continue
                assert ipaddress.ip_address(address) not in subnet, (
                    f"RWX subnet overlaps Service address {address}")
        self.check_nad_ranges(subnet)
        for hnc in list_cluster_cr(NETWORK, "v1beta1", "hostnetworkconfigs")["items"]:
            for address in hnc.get("spec", {}).get("ips", {}).values():
                assert not subnet.overlaps(ipaddress.ip_interface(address).network), (
                    f"RWX subnet overlaps HostNetworkConfig {hnc['metadata']['name']}")

    @staticmethod
    def check_nad_ranges(subnet):
        nads = client.CustomObjectsApi().list_cluster_custom_object(
            "k8s.cni.cncf.io", "v1", "network-attachment-definitions")["items"]
        for nad in nads:
            conf = json.loads(nad["spec"]["config"])
            for plugin in conf.get("plugins", [conf]):
                cidr = plugin.get("ipam", {}).get("range")
                if cidr:
                    assert not subnet.overlaps(ipaddress.ip_network(cidr)), (
                        f"RWX subnet overlaps NAD {nad['metadata']['name']}: {cidr}")

    def prepare_uplink(self):
        configs = self.network.list_vlan_configs()
        existing = {item["metadata"]["name"] for item in self.network.list_cluster_networks()}
        cn = self.select_network(existing)
        matching = [v for v in configs if v["spec"].get("clusterNetwork") == cn]
        for config in configs:
            spec = config["spec"]
            nics = spec.get("uplink", {}).get("nics", [])
            if spec.get("clusterNetwork") != cn:
                assert self.config.uplink not in nics, (
                    f"Uplink {self.config.uplink} belongs to {spec.get('clusterNetwork')}")
                continue
            assert nics == [self.config.uplink] and not spec.get("nodeSelector"), (
                f"Existing VlanConfig {config['metadata']['name']} conflicts with the lab uplink")
        self.config.cluster_network = cn
        if cn not in existing:
            self.cleanups.append(("delete cluster network", lambda: (
                self.network.delete_cluster_network(cn, wait=True))))
            self.network.create_cluster_network(cn)
        if not matching:
            absent(lambda: get_resource(NETWORK, "vlanconfigs", self.name))
            self.cleanups.append(("delete VLAN config", lambda: (
                self.network.delete_vlan_config(self.name, wait=True))))
            self.network.create_vlan_config(self.name, cn, self.config.uplink)

    def select_network(self, existing):
        cn = self.config.cluster_network
        suffix = f"-br.{self.config.vlan}"
        if len(cn + suffix) <= 15:
            return cn
        assert cn not in existing, (
            f"Existing ClusterNetwork {cn} produces interface {cn + suffix}, exceeding "
            "15 characters; configure a shorter RWX_CLUSTER_NETWORK on a free uplink")
        # The lab's VM-only network name may leave no room for a host VLAN
        # interface. Shorten only a network that this suite will create and own.
        short_name = cn[:15 - len(suffix)].rstrip("-")
        assert short_name not in existing, (
            f"Short RWX ClusterNetwork name {short_name} already exists")
        logging(f"Using suite-owned ClusterNetwork {short_name} instead of {cn} "
                f"for interface {short_name + suffix}; uplink={self.config.uplink}, "
                f"VLAN={self.config.vlan}")
        return short_name

    def check_vlan(self):
        statuses = list_cluster_cr(NETWORK, "v1beta1", "vlanstatuses")["items"]
        ready = {s["status"].get("node") for s in statuses
                 if s.get("status", {}).get("clusterNetwork") == self.config.cluster_network
                 and condition_ready(s["status"].get("conditions"))}
        assert set(self.nodes) <= ready, f"VLAN uplink not ready on {set(self.nodes) - ready}"

    def check_rwx(self):
        setting = self.setting.get("rwx-network")
        conditions = setting.get("status", {}).get("conditions", [])
        assert any(c["type"] == "hostIPsAssigned" and c["status"] == "True"
                   for c in conditions), f"RWX host addresses not assigned: {conditions}"
        hnc = get_resource(NETWORK, "hostnetworkconfigs", "rwx-network")
        spec = hnc["spec"]
        assert spec["clusterNetwork"] == self.config.cluster_network
        assert spec["vlanID"] == self.config.vlan
        assert set(self.nodes) <= set(spec.get("ips", {})), "Missing RWX host IPs"
        statuses = hnc.get("status", {}).get("nodeStatus", {})
        for node in self.nodes:
            address = ipaddress.ip_interface(spec["ips"][node])
            assert address.ip in ipaddress.ip_network(self.config.host_range)
            state = statuses.get(node, {})
            assert condition_ready(state.get("conditions")), f"HNC not ready: {node}: {state}"
            # Current network-controller versions report the applied address;
            # older versions repeat the cluster network and VLAN in nodeStatus.
            if "network" in state:
                observed = state["network"].get("ipv4")
                assert observed == str(address), (
                    f"HNC address mismatch on {node}: {observed} != {address}")
                continue
            assert (state.get("clusterNetwork") == self.config.cluster_network
                    and state.get("vlanID") == self.config.vlan), (
                f"HNC network mismatch on {node}: {state}")
        reference = setting["metadata"].get("annotations", {}).get(
            "rwx-network.settings.harvesterhci.io/net-attach-def", "")
        assert "/" in reference, "RWX NAD is not resolved"
        namespace, name = reference.split("/")
        nad = get_resource("k8s.cni.cncf.io", "network-attachment-definitions",
                           name, namespace, "v1")
        conf = json.loads(nad["spec"]["config"])
        ipams = [p["ipam"] for p in conf.get("plugins", [conf])
                 if p.get("ipam", {}).get("type") == "whereabouts"]
        assert len(ipams) == 1, "RWX NAD must use Whereabouts"
        expected = {*self.config.exclude, self.config.host_range, self.config.vip_range}
        assert expected <= set(ipams[0].get("exclude", [])), "RWX reservations not applied"
        assert ipams[0]["range"] == self.config.cidr
        lh = get_resource(LONGHORN, "settings", "endpoint-network-for-rwx-volume",
                          LH_SYSTEM, "v1beta2")
        assert lh.get("value") == reference, "Longhorn has not adopted the RWX NAD"
        self.nad = reference

    def restore_setting(self):
        # Setup may have failed after the controller created the NAD but before
        # check_rwx completed. Capture that reference before restoring the value.
        current = self.setting.get("rwx-network")
        self.nad = self.nad or current["metadata"].get("annotations", {}).get(
            "rwx-network.settings.harvesterhci.io/net-attach-def")
        self.setting.update("rwx-network", self.original_value)
        wait_for("RWX HostNetworkConfig removal", lambda: absent(
            lambda: get_resource(NETWORK, "hostnetworkconfigs", "rwx-network")))
        if self.nad:
            namespace, name = self.nad.split("/")
            wait_for("RWX NAD removal", lambda: absent(lambda: get_resource(
                "k8s.cni.cncf.io", "network-attachment-definitions", name, namespace, "v1")))
        wait_for("Longhorn RWX setting restoration", self.check_restored)

    @staticmethod
    def check_restored():
        setting = get_resource(LONGHORN, "settings", "endpoint-network-for-rwx-volume",
                               LH_SYSTEM, "v1beta2")
        assert not setting.get("value"), "Longhorn RWX endpoint network remains configured"

    def cleanup(self):
        errors = []
        for description, cleanup in reversed(self.cleanups):
            try:
                cleanup()
            except ApiException as error:
                if error.status != 404:
                    errors.append(f"{description}: {error}")
                    if description == "restore rwx-network":
                        break
            except Exception as error:
                errors.append(f"{description}: {error}")
                # Never remove a physical uplink while RWX teardown is incomplete.
                if description == "restore rwx-network":
                    break
        if errors:
            raise AssertionError("\n".join(errors))
        self.cleanups.clear()
