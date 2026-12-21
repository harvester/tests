""" Storage Keyword Wrapper

Layer 3: Keyword wrapper (NO direct API calls)
"""

import os
import sys

# Add the path to the utility module
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../'))) # noqa E402
from kubernetes.client.rest import ApiException  # noqa E402
from utility.utility import logging  # noqa E402
from constant import MIN_DATA_DISK_SIZE_BYTES  # noqa E402
from blockdevice import Blockdevice  # noqa E402
from storageclass import StorageClass  # noqa E402
from host_keywords import host_keywords  # noqa E402


class storage_keywords:
    """Storage keyword wrapper"""

    def __init__(self):
        """Initialize storage keywords with lazy loading"""
        self._blockdevice = None
        self._storageclass = None
        self._host = None

    @property
    def blockdevice(self):
        """Lazy initialize blockdevice to allow API client setup first"""
        if self._blockdevice is None:
            self._blockdevice = Blockdevice()
        return self._blockdevice

    @property
    def host(self):
        """Lazy initialize host_keywords to allow API client setup first"""
        if self._host is None:
            self._host = host_keywords()
        return self._host

    @property
    def storageclass(self):
        """Lazy initialize storageclass to allow API client setup first"""
        if self._storageclass is None:
            self._storageclass = StorageClass()
        return self._storageclass

    def list_blockdevices(self, namespace):
        return self.blockdevice.list(namespace)

    def get_blockdevice(self, name, namespace):
        return self.blockdevice.get(name, namespace)

    @staticmethod
    def _is_nvme_blockdevice(blockdevice):
        try:
            device_status = blockdevice.get("status", {}).get("deviceStatus", {})
            details = device_status.get("details", {})
            return any("nvme" in str(v).lower() for v in (
                details.get("storageController", ""),
                device_status.get("devPath", ""),
                details.get("busPath", ""),
            ))
        except Exception:
            logging(f"Unable to determine NVMe for blockdevice {blockdevice}", level="WARNING")
            return False

    def list_nvme_blockdevices(self, namespace):
        logging(f"Finding NVMe blockdevices in namespace {namespace}")
        nvme_blockdevices = [bd for bd in self.list_blockdevices(namespace)
                             if self._is_nvme_blockdevice(bd)]
        logging(f"Found {len(nvme_blockdevices)} NVMe blockdevices in namespace {namespace}")
        return nvme_blockdevices

    def pick_unprovisioned_nvme_disks(self, namespace: str) -> dict:
        """Pick one unprovisioned data disk per standard node.

        NVMe disks are preferred; other disk types (e.g. virtio in virtualized
        pipelines) are used as a fallback when a node has no free NVMe disk.
        """
        standard_node_names = self.host.get_standard_nodes()
        logging(f"Standard nodes: {standard_node_names}")

        # Sort so NVMe candidates come first; the first candidate per node wins
        candidates = sorted(self.list_blockdevices(namespace),
                            key=lambda bd: not self._is_nvme_blockdevice(bd))
        unprovisioned_disk_by_node = {}
        for blockdevice in candidates:
            node_name = blockdevice.get("spec", {}).get("nodeName")
            if not node_name or node_name not in standard_node_names:
                continue
            if node_name in unprovisioned_disk_by_node:
                continue

            disk_name = blockdevice.get("metadata", {}).get("name")
            if not disk_name:
                continue

            status = blockdevice.get("status", {})
            if status.get("provisionPhase") != "Unprovisioned":
                continue
            if status.get("state") != "Active":
                continue
            device_status = status.get("deviceStatus", {})
            if device_status.get("details", {}).get("deviceType") != "disk":
                continue
            size_bytes = device_status.get("capacity", {}).get("sizeBytes") or 0
            if size_bytes < MIN_DATA_DISK_SIZE_BYTES:
                continue

            if not self._is_nvme_blockdevice(blockdevice):
                logging(f"No NVMe disk available on node {node_name} in {namespace}, "
                        f"falling back to non-NVMe disk {disk_name}")
            unprovisioned_disk_by_node[node_name] = disk_name

        logging(f"Picked unprovisioned data disks: {unprovisioned_disk_by_node}")
        return unprovisioned_disk_by_node

    def provision_longhorn_storage(self, disk_name: str, engine_version: str, namespace: str):
        self.blockdevice.provision_longhorn_storage(disk_name, engine_version, namespace)

    def unprovision_longhorn_storage(self, disk_name: str, namespace: str):
        self.blockdevice.unprovision_longhorn_storage(disk_name, namespace)

    def get_provisioned_lhv2_disks(self, namespace: str) -> dict:
        """Map of node name -> blockdevice name for provisioned LHv2 disks"""
        disks = {}
        for bd in self.list_blockdevices(namespace):
            engine = (bd.get("spec", {}).get("provisioner", {})
                      .get("longhorn", {}).get("engineVersion"))
            if engine == "LonghornV2" and \
                    bd.get("status", {}).get("provisionPhase") == "Provisioned":
                disks[bd["spec"]["nodeName"]] = bd["metadata"]["name"]
        return disks

    def is_blockdevice_provisioned(self, name: str, namespace: str) -> bool:
        blockdevice = self.get_blockdevice(name, namespace)
        provision_phase = blockdevice and blockdevice.get("status", {}).get("provisionPhase")

        if provision_phase == "Provisioned":
            return True
        logging(f"Blockdevice {namespace}/{name} is not Provisioned but {provision_phase}")
        return False

    def get_lh_node(self, node_name: str):
        return self.host.get_lh_node(node_name)

    def get_lh_node_disk_status(self, node_name: str, disk_name: str):
        lh_node = self.get_lh_node(node_name)
        disk_status = lh_node.get("status", {}).get("diskStatus", {}).get(disk_name, {})
        return disk_status

    def get_lh_node_disk_status_condition(self, node_name, disk_name, condition_type):
        lh_node = self.get_lh_node(node_name)
        # status.diskStatus can be stale; the disk must also be in the node spec
        if disk_name not in ((lh_node or {}).get("spec", {}).get("disks", {})):
            return None
        disk_status = self.get_lh_node_disk_status(node_name, disk_name)
        for condition in disk_status.get("conditions", []):
            if condition.get("type") == condition_type:
                return condition.get("status")

    def create_storageclass(self, name, data_engine, number_of_replicas, disk_selector):
        return self.storageclass.create(
            name, data_engine, number_of_replicas, disk_selector
        )

    def delete_storageclass(self, name):
        return self.storageclass.delete(name)

    def get_storageclass(self, name):
        return self.storageclass.get(name)

    def identify_lvm_suitable_disks(self, min_size_gib=50):
        return self.blockdevice.identify_lvm_suitable(min_size_gib)

    def label_lvm_test_disks(self, disk_by_node, run_id):
        return self.blockdevice.label_lvm_test_disks(disk_by_node, run_id)

    def get_lvm_test_disks(self, run_id):
        return self.blockdevice.get_lvm_test_disks(run_id)

    def find_lvm_vg_node(self, run_id, vg_name):
        return self.blockdevice.find_lvm_vg_node(run_id, vg_name)

    def get_lvm_vg_node(self, run_id, vg_name):
        return self.blockdevice.get_lvm_vg_node(run_id, vg_name)

    def create_lvm_volume_groups(self, disk_by_node, vg_type="dm-thin"):
        return self.blockdevice.create_lvm_volume_groups(disk_by_node, vg_type)

    def cleanup_lvm_volume_groups(self, disk_by_node):
        return self.blockdevice.cleanup_lvm_volume_groups(disk_by_node)

    def create_lvm_storageclass(self, name, vg_name, vg_type, node):
        return self.storageclass.create_lvm(name, vg_name, vg_type, node)

    def create_encrypted_lvm_storageclass(self, name, vg_name, vg_type, node,
                                          secret_name, secret_namespace="default"):
        return self.storageclass.create_lvm(name, vg_name, vg_type, node,
                                            secret_name, secret_namespace)

    def try_create_encrypted_lvm_storageclass(self, name, vg_name, vg_type, node,
                                              secret_name, secret_namespace="default"):
        """Attempt to create an encrypted LVM StorageClass for negative
        testing; returns {success, code, message} instead of raising."""
        try:
            self.create_encrypted_lvm_storageclass(
                name, vg_name, vg_type, node, secret_name, secret_namespace)
            return {"success": True, "code": 201, "message": ""}
        except ApiException as e:
            return {"success": False, "code": e.status, "message": str(e.body or e)}
