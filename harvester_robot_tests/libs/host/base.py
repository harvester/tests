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

    @abstractmethod
    def delete_node(self, node_name):
        """Delete the Kubernetes node of a host"""
        raise NotImplementedError(self.unsupported_msg)

    @abstractmethod
    def add_node_finalizer(self, node_name, finalizer):
        """Add a finalizer to a node"""
        raise NotImplementedError(self.unsupported_msg)

    @abstractmethod
    def remove_node_finalizer(self, node_name, finalizer):
        """Remove a finalizer from a node"""
        raise NotImplementedError(self.unsupported_msg)

    @abstractmethod
    def set_lh_node_eviction_requested(self, node_name, requested):
        """Request or cancel the eviction of a Longhorn node"""
        raise NotImplementedError(self.unsupported_msg)

    @abstractmethod
    def create_lh_node(self, node_name):
        """Create a Longhorn node"""
        raise NotImplementedError(self.unsupported_msg)

    @abstractmethod
    def delete_lh_node(self, node_name):
        """Delete a Longhorn node"""
        raise NotImplementedError(self.unsupported_msg)
