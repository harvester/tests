"""
Base class for Host operations (optional - for common patterns)
"""
from abc import ABC, abstractmethod


class Base(ABC):
    def __init__(self):
        self.unsupported_msg = f"Unsupported by {self.__class__.__name__}, falling back."

    @abstractmethod
    def list_nodes(self):
        """List all nodes"""
        pass

    @abstractmethod
    def get_node_count(self):
        """Get total number of nodes"""
        pass

    @abstractmethod
    def get_node(self, node_name):
        """Get node details"""
        pass

    @abstractmethod
    def get_node_status(self, node_name):
        """Get node status"""
        pass

    @abstractmethod
    def get_node_by_index(self, index):
        """Get node name by index"""
        pass

    @abstractmethod
    def get_worker_nodes(self):
        """Get all worker nodes"""
        pass

    @abstractmethod
    def get_control_plane_nodes(self):
        """Get all control-plane nodes"""
        pass

    @abstractmethod
    def is_node_ready(self, node_name):
        """Check if a node is ready"""
        pass

    @abstractmethod
    def wait_for_node_ready(self, node_name, timeout):
        """Wait for a node to become ready"""
        pass

    @abstractmethod
    def cordon_node(self, node_name):
        """Cordon a node"""
        pass

    @abstractmethod
    def uncordon_node(self, node_name):
        """Uncordon a node"""
        pass

    @abstractmethod
    def drain_node(self, node_name, force, timeout):
        """Drain a node"""
        pass

    @abstractmethod
    def add_node_label(self, node_name, key, value):
        """Add a label to a node"""
        pass

    @abstractmethod
    def remove_node_label(self, node_name, key):
        """Remove a label from a node"""
        pass

    @abstractmethod
    def add_lh_node_disk_tag(self, node_name, disk_name, tag):
        """Add a tag to a Longhorn node disk"""
        raise NotImplementedError(self.unsupported_msg)

    @abstractmethod
    def remove_lh_node_disk_tag(self, node_name, disk_name, tag):
        """Remove a tag from a Longhorn node disk"""
        raise NotImplementedError(self.unsupported_msg)


class HostSettings(ABC):
    """Host settings with a UI implementation (Edit Config > Basics).
    Implemented by CRD and GUI; selected by HARVESTER_OPERATION_STRATEGY."""

    @abstractmethod
    def set_custom_name_and_console_url(self, node_name, custom_name, console_url):
        """Set the host's Custom Name and Console URL"""

    @abstractmethod
    def wait_for_custom_name(self, node_name, custom_name, timeout):
        """Wait until the host shows `custom_name`"""

    @abstractmethod
    def get_console_url(self, node_name):
        """The host's Console URL"""


class HostDisks(ABC):
    """Host disks with a UI implementation (Edit Config > Storage).
    `engine` is the Longhorn engine version: LonghornV1 or LonghornV2."""

    @abstractmethod
    def add_disk(self, node_name, dev_path, engine):
        """Add the unprovisioned device as a Longhorn disk"""

    @abstractmethod
    def remove_disk(self, node_name, dev_path):
        """Remove the device from the host's Longhorn disks"""

    @abstractmethod
    def wait_for_disk_provisioned(self, node_name, dev_path, engine, timeout):
        """Wait until the host shows the device provisioned with `engine`"""

    @abstractmethod
    def wait_for_disk_removed(self, node_name, dev_path, timeout):
        """Wait until the host no longer has the device as a disk"""
