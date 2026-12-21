"""
Base class for VM operations (optional - for common patterns)
"""
from abc import ABC, abstractmethod
import re
from shlex import quote

from constant import DEFAULT_NAMESPACE
from utility.ssh import exec_command_in_vm

DATA_FILE = "harvester-test-data"


class Base(ABC):
    """Base class for VM implementations"""

    def write_data(self, vm_name, data_size_mb, username, pkey=None,
                   path=DATA_FILE):
        """Write random guest data, flush it to disk, and return its SHA-256."""
        size = int(data_size_mb)
        if size <= 0:
            raise ValueError("Data size must be a positive number of MiB")
        command = (
            f"dd if=/dev/urandom of={quote(path)} bs=1M count={size} status=none"
            f" && sync && sha256sum < {quote(path)}"
        )
        return self._run_checksum(vm_name, command, username, pkey)

    def get_data_checksum(self, vm_name, username, pkey=None,
                          path=DATA_FILE):
        """Read the guest file again and return its SHA-256."""
        return self._run_checksum(vm_name, f"sha256sum < {quote(path)}", username, pkey)

    def _run_checksum(self, vm_name, command, username, pkey):
        output = exec_command_in_vm(vm_name, command, username, pkey=pkey, check=True)
        match = re.fullmatch(r"([0-9a-f]{64})  -", output.strip())
        if not match:
            raise AssertionError(f"Invalid SHA-256 output from VM {vm_name}: {output}")
        return match.group(1)

    @abstractmethod
    def create(self, vm_name, image_id, cpu, memory, **kwargs):
        """Create a virtual machine"""
        pass

    @abstractmethod
    def delete(self, vm_name):
        """Delete a virtual machine"""
        pass

    @abstractmethod
    def start(self, vm_name):
        """Start a VM"""
        pass

    @abstractmethod
    def stop(self, vm_name):
        """Stop a VM"""
        pass

    @abstractmethod
    def restart(self, vm_name):
        """Restart a VM"""
        pass

    @abstractmethod
    def migrate(self, vm_name, target_node):
        """Migrate a VM to a target node"""
        pass

    @abstractmethod
    def wait_for_running(self, vm_name, timeout):
        """Wait for VM to be running"""
        pass

    @abstractmethod
    def wait_for_stopped(self, vm_name, timeout):
        """Wait for VM to be stopped"""
        pass

    @abstractmethod
    def wait_for_deleted(self, vm_name, timeout):
        """Wait for VM to be deleted"""
        pass

    @abstractmethod
    def list(self, namespace=DEFAULT_NAMESPACE):
        """List VMs in a namespace"""
        pass

    @abstractmethod
    def get_status(self, vm_name):
        """Get VM status"""
        pass

    @abstractmethod
    def cleanup(self):
        """Clean up test resources"""
        pass

    @abstractmethod
    def update_disk_size(self, vm_name, disk_name, new_size, namespace=DEFAULT_NAMESPACE):
        """Update VM disk size via volumeClaimTemplates annotation."""
        pass
