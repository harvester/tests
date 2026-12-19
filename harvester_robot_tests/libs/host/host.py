"""
Host Component - delegates to Rest implementation
"""
from constant import HarvesterOperationStrategy
from host.rest import Rest
from host.crd import CRD
from host.base import Base
from host.gui import GUI
from utility.utility import get_operation_strategy


class Host(Base):
    # Set desired operation strategy here
    _strategy = HarvesterOperationStrategy.CRD

    def __init__(self):
        if self._strategy == HarvesterOperationStrategy.CRD:
            self.host = CRD()
        else:
            self.host = Rest()
        # Host settings and disks have a UI implementation and follow the
        # selected strategy; all other host operations stay on self.host (CRD).
        self.api_settings = CRD()
        self.settings = (GUI() if get_operation_strategy() == HarvesterOperationStrategy.GUI
                         else self.api_settings)
        self.disks = self.settings

    # ---- host settings: user actions and checks (selected strategy) ----
    def set_custom_name_and_console_url(self, node_name, custom_name, console_url):
        return self.settings.set_custom_name_and_console_url(node_name, custom_name, console_url)

    def set_custom_name_in_yaml(self, node_name, custom_name):
        if not isinstance(self.settings, GUI):
            raise RuntimeError("Editing the host YAML is UI-only; "
                               "run with HARVESTER_OPERATION_STRATEGY=gui")
        return self.settings.set_custom_name_in_yaml(node_name, custom_name)

    def wait_for_custom_name(self, node_name, custom_name, timeout):
        return self.settings.wait_for_custom_name(node_name, custom_name, timeout)

    def get_console_url(self, node_name):
        return self.settings.get_console_url(node_name)

    # ---- host disks: user actions and checks (selected strategy) ----
    def add_disk(self, node_name, dev_path, engine):
        return self.disks.add_disk(node_name, dev_path, engine)

    def remove_disk(self, node_name, dev_path):
        return self.disks.remove_disk(node_name, dev_path)

    def wait_for_disk_provisioned(self, node_name, dev_path, engine, timeout):
        return self.disks.wait_for_disk_provisioned(node_name, dev_path, engine, timeout)

    def wait_for_disk_removed(self, node_name, dev_path, timeout):
        return self.disks.wait_for_disk_removed(node_name, dev_path, timeout)

    # ---- host settings: cleanup (always API) ----
    def clear_custom_name_and_console_url(self, node_name):
        return self.api_settings.clear_custom_name_and_console_url(node_name)

    def list_nodes(self):
        return self.host.list_nodes()

    def get_node_count(self):
        return self.host.get_node_count()

    def get_node(self, node_name):
        return self.host.get_node(node_name)

    def get_node_by_index(self, index):
        return self.host.get_node_by_index(index)

    def get_worker_nodes(self):
        return self.host.get_worker_nodes()

    def get_control_plane_nodes(self):
        return self.host.get_control_plane_nodes()

    def get_witness_nodes(self):
        nodes = self.host.get_witness_nodes()
        print(f"Witness nodes: {nodes}")
        return nodes

    def get_standard_nodes(self):
        nodes = self.host.get_standard_nodes()
        print(f"Standard nodes: {nodes}")
        return nodes

    def get_node_status(self, node_name):
        return self.host.get_node_status(node_name)

    def is_node_ready(self, node_name):
        return self.host.is_node_ready(node_name)

    def wait_for_node_ready(self, node_name, timeout):
        return self.host.wait_for_node_ready(node_name, timeout)

    def cordon_node(self, node_name):
        return self.host.cordon_node(node_name)

    def uncordon_node(self, node_name):
        return self.host.uncordon_node(node_name)

    def drain_node(self, node_name, force, timeout):
        return self.host.drain_node(node_name, force, timeout)

    def add_node_label(self, node_name, key, value):
        return self.host.add_node_label(node_name, key, value)

    def remove_node_label(self, node_name, key):
        return self.host.remove_node_label(node_name, key)

    def get_node_capacity(self, node_name):
        return self.host.get_node_capacity(node_name)

    def get_node_resource_utilization(self, node_name):
        return self.host.get_node_resource_utilization(node_name)

    def get_node_vms(self, node_name):
        return self.host.get_node_vms(node_name)

    def cleanup(self):
        return self.host.cleanup()

    # Longhorn Node
    def get_lh_node(self, node_name):
        return self.host.get_lh_node(node_name)

    def add_lh_node_disk_tag(self, node_name, disk_name, tag):
        self.host.add_lh_node_disk_tag(node_name, disk_name, tag)

    def remove_lh_node_disk_tag(self, node_name, disk_name, tag):
        self.host.remove_lh_node_disk_tag(node_name, disk_name, tag)
