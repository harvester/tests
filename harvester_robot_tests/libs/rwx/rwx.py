"""Simulate CSI create/publish and test VIP-backed NFS recovery from a VM."""

import ipaddress
import json
import os
from pathlib import Path
import subprocess
import time

from kubernetes import client
from kubernetes.client.rest import ApiException

from crd import create_cr, delete_cr, patch_cr
from pod.pod import Pod
from storageclass.storageclass import StorageClass
from volume.volume import Volume
from rwx.config import Config
from rwx.guest import Guest
from rwx.network import RWXNetwork
from rwx.node_probe import NodeProbe
from rwx.checks import (
    HARVESTER, LONGHORN, SYSTEM, LH_SYSTEM, NET_ATTACH, VOLUME_LABEL,
    absent, assert_replacement, get_resource, rwx_ip, wait_for,
)


class RWX:
    def __init__(self, name, output_dir):
        if os.getenv("HARVESTER_OPERATION_STRATEGY", "crd").lower() != "crd":
            raise ValueError("RWX resilience requires HARVESTER_OPERATION_STRATEGY=crd")
        self.name = name
        self.output = Path(output_dir) / "diagnostics"
        self.config = Config.from_env()
        self.network = RWXNetwork(self.config, name)
        self.core = client.CoreV1Api()
        self.custom = client.CustomObjectsApi()
        self.pod = Pod()
        self.sc = StorageClass()
        self.volume = Volume()
        self.guest = None
        self.cleanups = []
        self.volume_name = None
        self.before = None

    def prepare_network(self):
        self.network.prepare()

    def reserve_address(self):
        namespace, nad_name = self.network.nad.split("/")
        annotations = {NET_ATTACH: json.dumps([{
            "name": nad_name, "namespace": namespace, "interface": "rwx0",
        }])}
        spec = {
            "automountServiceAccountToken": False,
            "restartPolicy": "Never", "terminationGracePeriodSeconds": 5,
            "nodeSelector": {f"network.harvesterhci.io/{self.config.cluster_network}": "true"},
            "containers": [{
                "name": "holder", "image": os.getenv("RWX_HOLDER_IMAGE", "busybox:1.37.0"),
                "command": ["sleep", "infinity"],
                "resources": {"requests": {"cpu": "10m", "memory": "16Mi"}},
            }],
        }
        absent(lambda: self.core.read_namespaced_pod(self.name, LH_SYSTEM))
        self.cleanups.append(("delete IP holder", self.delete_holder))
        self.pod.create(self.name, LH_SYSTEM, spec, annotations=annotations)
        self.holder_ip = wait_for("RWX address holder", self.check_holder)

    def check_holder(self):
        pod = self.core.read_namespaced_pod(self.name, LH_SYSTEM)
        assert any(c.type == "Ready" and c.status == "True"
                   for c in pod.status.conditions or []), "IP holder is not ready"
        return rwx_ip(pod, self.network.nad)

    def create_volume(self):
        assert not self.sc.get(self.name), "Suite StorageClass name already exists"
        self.cleanups.append(("delete StorageClass", lambda: self.sc.delete(self.name)))
        self.sc.create(self.name, "v1", min(3, len(self.network.nodes)), "", migratable=False)
        absent(lambda: self.core.read_namespaced_persistent_volume_claim(self.name, "default"))
        self.cleanups.append(("delete RWX volume", self.delete_volume))
        self.volume.create(self.name, "1Gi", None, "blockdev", storage_class=self.name,
                           volume_mode="Filesystem", access_mode="ReadWriteMany")
        self.volume_name = wait_for("RWX PVC binding", self.bound_volume)
        body = {
            "apiVersion": f"{HARVESTER}/v1beta1", "kind": "NetworkFilesystem",
            "metadata": {"name": self.volume_name, "namespace": SYSTEM},
            "spec": {"networkFSName": self.volume_name,
                     "desiredState": "Disabled", "provisioner": "longhorn"},
        }
        absent(lambda: self.get_networkfs())
        self.cleanups.append(("disable/delete NetworkFilesystem", self.delete_networkfs))
        create_cr(HARVESTER, "v1beta1", SYSTEM, "networkfilesystems", body)
        wait_for("disabled NetworkFilesystem", lambda: self.check_networkfs_state("Disabled"))

    def bound_volume(self):
        pvc = self.core.read_namespaced_persistent_volume_claim(self.name, "default")
        assert pvc.status.phase == "Bound" and pvc.spec.volume_name, "RWX PVC is not Bound"
        return pvc.spec.volume_name

    def get_networkfs(self):
        return get_resource(HARVESTER, "networkfilesystems", self.volume_name, SYSTEM)

    def check_networkfs_state(self, state):
        networkfs = self.get_networkfs()
        assert networkfs.get("status", {}).get("state") == state, (
            f"NetworkFilesystem is not {state}: {networkfs.get('status')}")
        return networkfs

    def enable_volume(self):
        patch_cr(HARVESTER, "v1beta1", SYSTEM, "networkfilesystems", self.volume_name,
                 {"spec": {"desiredState": "Enabled"}})
        self.before = wait_for("VIP-backed NetworkFilesystem", self.endpoint)
        assert self.before["pod_ip"] != self.holder_ip, "Share Manager reused the held address"

    def endpoint(self):
        networkfs = self.check_networkfs_state("Enabled")
        assert networkfs["status"].get("status") == "Ready", "NFS endpoint is not ready"
        services = self.core.list_namespaced_service(
            LH_SYSTEM, label_selector=f"{VOLUME_LABEL}={self.volume_name}",
        ).items
        assert len(services) == 1, "No unique RWX VIP Service"
        service = services[0]
        assert service.spec.type == "LoadBalancer" and not service.spec.selector
        vip = service.spec.load_balancer_ip
        assert vip and ipaddress.ip_address(vip) in ipaddress.ip_network(self.config.vip_range), (
            f"VIP not allocated from RWX_VIP_RANGE: {vip}")
        assert networkfs["status"]["endpoint"] == vip, (
            f"NetworkFilesystem endpoint {networkfs['status']['endpoint']} != VIP {vip}")
        pod = self.core.read_namespaced_pod(f"share-manager-{self.volume_name}", LH_SYSTEM)
        assert not pod.metadata.deletion_timestamp
        assert any(c.type == "Ready" and c.status == "True"
                   for c in pod.status.conditions or []), "Share Manager is not ready"
        address = rwx_ip(pod, self.network.nad)
        slices = client.DiscoveryV1Api().list_namespaced_endpoint_slice(
            LH_SYSTEM, label_selector=f"kubernetes.io/service-name={service.metadata.name}",
        ).items
        addresses = {ip for item in slices for endpoint in item.endpoints
                     if endpoint.conditions and endpoint.conditions.ready
                     for ip in endpoint.addresses}
        assert addresses == {address}, f"EndpointSlice has stale addresses: {addresses}"
        return {"vip": vip, "pod_ip": address, "pod_uid": pod.metadata.uid,
                "service_uid": service.metadata.uid}

    def create_guest(self, image_url):
        self.guest = Guest(self.name, self.config)
        self.guest.create(image_url)
        self.guest.mount_and_write(self.before["vip"], self.volume_name)

    def delete_holder(self):
        try:
            self.core.delete_namespaced_pod(self.name, LH_SYSTEM)
        except ApiException as error:
            if error.status != 404:
                raise
        wait_for("IP holder deletion", lambda: absent(
            lambda: self.core.read_namespaced_pod(self.name, LH_SYSTEM)))
        wait_for("Whereabouts reservation release", self.check_reservation_released)

    def check_reservation_released(self):
        pools = self.custom.list_cluster_custom_object(
            "whereabouts.cni.cncf.io", "v1alpha1", "ippools")["items"]
        reservations = self.custom.list_cluster_custom_object(
            "whereabouts.cni.cncf.io", "v1alpha1", "overlappingrangeipreservations")["items"]
        pod_ref = f"{LH_SYSTEM}/{self.name}"
        assert not any(a.get("podref") == pod_ref for pool in pools
                       for a in pool.get("spec", {}).get("allocations", {}).values()), (
            "IP holder still owns a Whereabouts allocation")
        assert not any(r.get("spec", {}).get("podref") == pod_ref for r in reservations), (
            "IP holder still owns an overlapping-range reservation")

    def replace_share_manager(self):
        self.delete_holder()
        self.checkpoint = self.guest.progress()
        self.recovery_deadline = time.monotonic() + self.config.timeout
        # UID precondition prevents deleting an already replaced pod on a retry.
        self.core.delete_namespaced_pod(
            f"share-manager-{self.volume_name}", LH_SYSTEM,
            body=client.V1DeleteOptions(
                preconditions=client.V1Preconditions(uid=self.before["pod_uid"])),
        )

    def verify_recovery(self):
        wait_for("Share Manager IP change and VIP recovery",
                 self.check_replacement, self.remaining_time())
        # A write between the pre-delete checkpoint and pod termination is not
        # proof of recovery. Require a new flushed write after endpoint recovery.
        checkpoint = max(self.checkpoint, self.guest.progress())
        wait_for("original guest writer recovery",
                 lambda: self.guest.check_recovery(checkpoint), self.remaining_time())

    def remaining_time(self):
        remaining = self.recovery_deadline - time.monotonic()
        assert remaining > 0, "RWX recovery exceeded its deadline"
        return remaining

    def check_replacement(self):
        after = self.endpoint()
        assert_replacement(self.before, after)
        assert after["pod_ip"] == self.holder_ip, (
            f"Replacement did not reuse the released address: {after}")
        pod = self.core.read_namespaced_pod(f"share-manager-{self.volume_name}", LH_SYSTEM)
        states = pod.status.ephemeral_container_statuses or []
        announcer = next((c for c in states if c.name == "announce-rwx-address"), None)
        assert announcer and announcer.state.terminated, "RWX address announcer has not finished"
        assert announcer.state.terminated.exit_code == 0, "RWX address announcer failed"

    def delete_networkfs(self):
        try:
            patch_cr(HARVESTER, "v1beta1", SYSTEM, "networkfilesystems", self.volume_name,
                     {"spec": {"desiredState": "Disabled"}})
            wait_for("disabled NetworkFilesystem", lambda: self.check_networkfs_state("Disabled"))
            delete_cr(HARVESTER, "v1beta1", SYSTEM, "networkfilesystems", self.volume_name)
        except ApiException as error:
            if error.status != 404:
                raise
        wait_for("NetworkFilesystem deletion", lambda: absent(self.get_networkfs))

    def delete_volume(self):
        if not self.volume_name:
            try:
                pvc = self.core.read_namespaced_persistent_volume_claim(self.name, "default")
                self.volume_name = pvc.spec.volume_name
            except ApiException as error:
                if error.status != 404:
                    raise
        self.volume.delete(self.name, wait=True)
        if not self.volume_name:
            return
        wait_for("Longhorn volume deletion", lambda: absent(lambda: get_resource(
            LONGHORN, "volumes", self.volume_name, LH_SYSTEM, "v1beta2")))
        wait_for("VIP Service deletion", self.check_service_deleted)

    def check_service_deleted(self):
        services = self.core.list_namespaced_service(
            LH_SYSTEM, label_selector=f"{VOLUME_LABEL}={self.volume_name}").items
        assert not services, "RWX VIP Service still exists"

    def diagnostics(self):
        self.output.mkdir(parents=True, exist_ok=True)
        resources = [
            ("network", ["get", "settings.harvesterhci.io", "rwx-network", "-o", "yaml"]),
            ("host-network", ["get", "hostnetworkconfigs", "-o", "yaml"]),
            ("vlans", ["get", "vlanconfigs,vlanstatuses", "-o", "yaml"]),
            ("nads", ["get", "network-attachment-definitions", "-A", "-o", "yaml"]),
            ("nfs", ["get", "networkfilesystems", "-n", SYSTEM, "-o", "yaml"]),
            ("longhorn", ["get", "volumes.longhorn.io,sharemanagers.longhorn.io,"
                          "volumeattachments.longhorn.io", "-n", LH_SYSTEM, "-o", "yaml"]),
            ("endpoints", ["get", "pods,services,endpointslices", "-n", LH_SYSTEM, "-o", "yaml"]),
            ("guest", ["get", "vm,vmi,pvc", "-n", "default", "-o", "yaml"]),
            ("pod-placement", ["get", "pods", "-A", "-o", "wide"]),
            ("events", ["get", "events", "-A", "--sort-by=.lastTimestamp"]),
        ]
        for filename, args in resources:
            self.save_command(filename, ["kubectl", "--request-timeout=20s", *args])
        for component in ("harvester", "harvester-networkfs-manager"):
            self.save_logs(component, SYSTEM, "-l", f"app.kubernetes.io/name={component}",
                           "--all-containers=true")
        if self.volume_name:
            pod = f"share-manager-{self.volume_name}"
            self.save_logs("share-manager", LH_SYSTEM, pod, "-c", "share-manager")
            self.save_logs("announcer", LH_SYSTEM, pod, "-c", "announce-rwx-address")
        self.save_network_logs()
        self.save_guest_diagnostics()

    def save_logs(self, name, namespace, *args):
        self.save_command(name, [
            "kubectl", "--request-timeout=20s", "logs", "-n", namespace, *args,
            "--tail=200", "--prefix=true", "--timestamps=true",
        ])

    def save_network_logs(self):
        # kube-vip may be a chart workload or a static pod in a different namespace.
        try:
            pods = self.core.list_pod_for_all_namespaces(_request_timeout=10).items
        except Exception as error:
            (self.output / "network-log-discovery.txt").write_text(str(error))
            return
        for component in ("kube-vip", "kube-proxy"):
            matches = [p for p in pods if any(c.name == component for c in p.spec.containers)]
            if not matches:
                (self.output / f"{component}.txt").write_text("No matching pods found\n")
            for pod in matches:
                namespace, name = pod.metadata.namespace, pod.metadata.name
                filename = f"{component}-{namespace}-{name}"
                self.save_logs(filename, namespace, name, "-c", component)
                self.save_command(f"{filename}-pod", [
                    "kubectl", "--request-timeout=20s", "get", "pod", name,
                    "-n", namespace, "-o", "yaml",
                ])

    def save_guest_diagnostics(self):
        if not self.guest:
            return
        output = []
        targets = {}
        nodes = {}
        if self.before:
            targets = {"vip": self.before["vip"], "share-manager": self.before["pod_ip"]}
        if self.volume_name:
            try:
                pod = self.core.read_namespaced_pod(
                    f"share-manager-{self.volume_name}", LH_SYSTEM, _request_timeout=10)
                targets["share-manager"] = rwx_ip(pod, self.network.nad)
                nodes["share-manager"] = pod.spec.node_name
            except Exception as error:
                output.append(f"Share Manager lookup failed; using last observed IP: {error}")
            self.save_command("share-manager-network", [
                "kubectl", "--request-timeout=20s", "exec", "-n", LH_SYSTEM,
                f"share-manager-{self.volume_name}", "-c", "share-manager", "--", "sh", "-c",
                "ip address; ip rule; ip route show table all; ip neigh; "
                "cat /proc/sys/net/ipv4/conf/*/rp_filter",
            ])
        probe = NodeProbe(self.core, self.output, self.save_command, self.name)
        self.cleanups.append(("delete diagnostic pods", probe.cleanup))
        try:
            nodes.update(self.get_probe_nodes(output))
            (self.output / "node-probe-topology.json").write_text(json.dumps({
                "nodes": nodes, "targets": targets, "guest": self.config.vm_address,
            }, indent=2))
            addresses = [*targets.values(), self.config.vm_address.split("/")[0]]
            try:
                probe.start({node for node in nodes.values() if node}, addresses)
            except Exception as error:
                output.append(f"Node capture setup failed: {error}")
            try:
                output.append(self.guest.diagnostics(targets))
            except Exception as error:
                output.append(str(error))
        finally:
            (self.output / "guest-io.txt").write_text("\n".join(output))
            probe.finish()

    def get_probe_nodes(self, output):
        nodes = {}
        try:
            vmi = self.custom.get_namespaced_custom_object(
                "kubevirt.io", "v1", "default", "virtualmachineinstances", self.name,
                _request_timeout=10)
            nodes["guest"] = vmi.get("status", {}).get("nodeName")
        except Exception as error:
            output.append(f"Guest node lookup failed: {error}")
        if not self.volume_name:
            return nodes
        try:
            services = self.core.list_namespaced_service(
                LH_SYSTEM, label_selector=f"{VOLUME_LABEL}={self.volume_name}",
                _request_timeout=10).items
            for service in services:
                nodes["vip"] = (service.metadata.annotations or {}).get("kube-vip.io/vipHost")
        except Exception as error:
            output.append(f"VIP node lookup failed: {error}")
        return nodes

    def save_command(self, name, command):
        try:
            result = subprocess.run(command, capture_output=True, text=True, timeout=30)
            output = result.stdout + result.stderr
            if result.returncode:
                output = f"Command exited {result.returncode}\n{output}"
        except subprocess.TimeoutExpired as error:
            output = f"Command timed out after {error.timeout}s\n"
            for stream in (error.stdout, error.stderr):
                if stream:
                    if isinstance(stream, bytes):
                        stream = stream.decode(errors="replace")
                    output += stream
        except Exception as error:
            output = str(error)
        (self.output / f"{name}.txt").write_text(output)

    def cleanup(self):
        errors = []
        if self.guest:
            try:
                self.guest.cleanup()
            except Exception as error:
                errors.append(str(error))
        for description, cleanup in reversed(self.cleanups):
            try:
                cleanup()
            except Exception as error:
                errors.append(f"{description}: {error}")
        # Preserve the network if consumers failed to disappear.
        if not errors:
            try:
                self.network.cleanup()
            except Exception as error:
                errors.append(str(error))
        if errors:
            raise AssertionError("RWX cleanup failed:\n" + "\n".join(errors))
        self.cleanups.clear()
