
"""
VM Keywords - creates VM() instance and delegates - NO direct API calls!
"""
import os
import sys
from datetime import datetime, timedelta
from time import sleep

# Add the path to the utility module
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../'))) # noqa E402
from utility.utility import logging # noqa E402
from utility.ssh import exec_command_in_vm # noqa E402
from vm import VM # noqa E402
from constant import DEFAULT_TIMEOUT, DEFAULT_TIMEOUT_SHORT, DEFAULT_NAMESPACE # noqa E402


class vm_keywords:
    """VM keyword wrapper - creates VM component and delegates"""

    def __init__(self):
        self.vm = VM()

    def cleanup_vms(self):
        """Clean up all test VMs"""
        self.vm.cleanup()

    def create_vm(self, vm_name, image_id, cpu=2, memory="4Gi", **kwargs):
        """Create a virtual machine"""
        logging(f'Creating VM {vm_name} with image {image_id}, {cpu}C/{memory} and {kwargs}')
        self.vm.create(vm_name, image_id, cpu, memory, **kwargs)

    def delete_vm(self, vm_name):
        """Delete a virtual machine"""
        logging(f'Deleting VM {vm_name}')
        self.vm.delete(vm_name)

    def list_vms(self, namespace=DEFAULT_NAMESPACE, name_prefix=None):
        """List VMs, optionally filtered by name prefix"""
        logging(f'Listing VMs in namespace {namespace}'
                + (f' with prefix {name_prefix}' if name_prefix else ''))
        vms = self.vm.list(namespace)
        if name_prefix:
            vms = [vm for vm in vms
                   if vm.get("metadata", {}).get("name", "").startswith(name_prefix)]
        return [vm.get("metadata", {}).get("name") for vm in vms]

    def start_vm(self, vm_name):
        """Start a stopped VM"""
        logging(f'Starting VM {vm_name}')
        self.vm.start(vm_name)

    def stop_vm(self, vm_name):
        """Stop a running VM"""
        logging(f'Stopping VM {vm_name}')
        self.vm.stop(vm_name)

    def restart_vm(self, vm_name):
        """Restart a VM"""
        logging(f'Restarting VM {vm_name}')
        self.vm.restart(vm_name)

    def softreboot_vm(self, vm_name):
        """Soft-reboot a running VM (guest-level reboot)"""
        logging(f'Soft-rebooting VM {vm_name}')
        self.vm.softreboot(vm_name)

    def wait_for_vm_agent_connected(self, vm_name, timeout=DEFAULT_TIMEOUT):
        """Wait until the VM's guest agent connects (AgentConnected condition appears)"""
        logging(f'Waiting for VM {vm_name} guest agent to connect')
        return self.vm.wait_for_agent_connected(vm_name, timeout)

    def wait_for_vm_agent_disconnected(self, vm_name, timeout=DEFAULT_TIMEOUT):
        """Wait until the VM's guest agent disconnects (AgentConnected condition is removed)"""
        logging(f'Waiting for VM {vm_name} guest agent to disconnect')
        return self.vm.wait_for_agent_disconnected(vm_name, timeout)

    def verify_agent_probe_time_updated(self, old_probe_time, new_probe_time):
        """Assert the guest agent's lastProbeTime advanced after a soft-reboot"""
        old_t = datetime.strptime(old_probe_time, '%Y-%m-%dT%H:%M:%SZ')
        new_t = datetime.strptime(new_probe_time, '%Y-%m-%dT%H:%M:%SZ')
        assert new_t > old_t, (
            "Agent's probe time is not updated. "
            f"Before soft-reboot: {old_t}, After soft-reboot: {new_t}"
        )

    def migrate_vm(self, vm_name, target_node):
        """Migrate VM to target node"""
        logging(f'Migrating VM {vm_name} to {target_node}')
        self.vm.migrate(vm_name, target_node)

    def get_vm_node(self, vm_name):
        """Return the node currently running the VM, or None when not running"""
        node = self.vm.get_node(vm_name)
        logging(f'VM {vm_name} is running on node {node}')
        return node

    def wait_for_vm_migrated_away_from(self, vm_name, original_node,
                                       timeout=DEFAULT_TIMEOUT):
        """Wait until the VM is Running on a node other than original_node

        Returns:
            str: The node the VM ended up on
        """
        logging(f'Waiting for VM {vm_name} to leave node {original_node}')
        return self.vm.wait_for_migrated_away_from(vm_name, original_node, int(timeout))

    def get_vm_annotations(self, vm_name):
        """Return the VM object's metadata.annotations"""
        logging(f'Getting annotations of VM {vm_name}')
        return self.vm.get_annotations(vm_name)

    def pause_vm(self, vm_name):
        """Pause a running VM"""
        logging(f'Pausing VM {vm_name}')
        self.vm.pause(vm_name)

    def unpause_vm(self, vm_name):
        """Unpause a paused VM"""
        logging(f'Unpausing VM {vm_name}')
        self.vm.unpause(vm_name)

    def wait_for_vm_paused(self, vm_name, timeout=DEFAULT_TIMEOUT):
        """Wait for a VM to be paused"""
        logging(f'Waiting for VM {vm_name} to be paused')
        self.vm.wait_for_paused(vm_name, timeout)

    def storage_migrate_vm(self, vm_name, source_volume, target_volume):
        """Start an online storage migration of a VM volume"""
        logging(f'Migrating volume {source_volume} of VM {vm_name} to {target_volume}')
        self.vm.storage_migrate(vm_name, source_volume, target_volume)

    def cancel_vm_storage_migration(self, vm_name):
        """Cancel the online storage migration of a VM"""
        logging(f'Cancelling the storage migration of VM {vm_name}')
        self.vm.cancel_storage_migration(vm_name)

    def abort_vm_migration(self, vm_name):
        """Abort the current migration of a VM"""
        logging(f'Aborting the migration of VM {vm_name}')
        self.vm.abort_migration(vm_name)

    def get_vmi_annotations(self, vm_name):
        """Return the VMI object's metadata.annotations"""
        return self.vm.get_vmi_annotations(vm_name)

    def set_vmi_annotations(self, vm_name, annotations):
        """Merge annotations into the VMI object's metadata.annotations"""
        self.vm.set_vmi_annotations(vm_name, dict(annotations))

    def list_vm_migrations(self, vm_name):
        """Return {name: phase} of the VM's VirtualMachineInstanceMigrations"""
        return self.vm.list_migrations(vm_name)

    def wait_for_vm_migration_phase(self, vm_name, phases, timeout=DEFAULT_TIMEOUT_SHORT):
        """Wait until a migration of the VM reaches one of the given phases"""
        if isinstance(phases, str):
            phases = [phases]
        return self.vm.wait_for_migration_phase(vm_name, list(phases), timeout)

    def get_vm_actions(self, vm_name):
        return self.vm.get_actions(vm_name)

    def try_get_vm(self, vm_name):
        """Attempt to get a VM for negative testing; returns result dict"""
        logging(f'Attempting to get VM {vm_name} (negative test)')
        return self.vm.try_get(vm_name)

    def try_delete_vm(self, vm_name):
        """Attempt to delete a VM for negative testing; returns result dict"""
        logging(f'Attempting to delete VM {vm_name} (negative test)')
        return self.vm.try_delete(vm_name)

    def add_volume_to_vm(self, vm_name, disk_name, volume_name):
        """Hot-plug an existing volume into a running VM"""
        logging(f'Hot-plugging volume {volume_name} as {disk_name} into {vm_name}')
        self.vm.add_volume(vm_name, disk_name, volume_name)

    def remove_volume_from_vm(self, vm_name, disk_name):
        """Hot-unplug a disk from a running VM"""
        logging(f'Hot-unplugging disk {disk_name} from {vm_name}')
        self.vm.remove_volume(vm_name, disk_name)

    def wait_for_vm_volume_hotplugged(self, vm_name, disk_name, timeout=DEFAULT_TIMEOUT):
        """Wait for a hot-plugged disk to be Ready"""
        self.vm.wait_for_volume_hotplugged(vm_name, disk_name, timeout)

    def wait_for_vm_volume_unplugged(self, vm_name, disk_name, timeout=DEFAULT_TIMEOUT):
        """Wait for a disk to be detached"""
        self.vm.wait_for_volume_unplugged(vm_name, disk_name, timeout)

    def get_vm_disk_names(self, vm_name):
        """Return the disk names declared in the VM spec"""
        return self.vm.get_disk_names(vm_name)

    def wait_for_vm_running(self, vm_name, timeout=DEFAULT_TIMEOUT):
        """Wait for VM to reach running state"""
        logging(f'Waiting for VM {vm_name} to be running')
        self.vm.wait_for_running(vm_name, timeout)

    def wait_for_vm_condition(self, vm_name, condition_type, condition_status,
                              timeout=DEFAULT_TIMEOUT, match_field="type"):
        """Wait until a VM's status.conditions reaches the expected state.

        match_field selects whether condition_type is compared against the
        condition's `type` (default) or `reason` field -- some conditions
        (e.g. GuestNotRunning, Unschedulable) are only distinguishable by
        `reason`.
        """
        logging(f'Waiting for VM {vm_name} condition {match_field}={condition_type} '
                f'to reach status={condition_status}')
        return self.vm.wait_vm_condition(vm_name, condition_type, condition_status,
                                         timeout, match_field=match_field)

    def wait_for_vm_stopped(self, vm_name, timeout=DEFAULT_TIMEOUT):
        """Wait for VM to stop"""
        logging(f'Waiting for VM {vm_name} to be stopped')
        self.vm.wait_for_stopped(vm_name, timeout)

    def wait_for_vm_deleted(self, vm_name, timeout=DEFAULT_TIMEOUT):
        """Wait for VM to be deleted"""
        logging(f'Waiting for VM {vm_name} to be deleted')
        self.vm.wait_for_deleted(vm_name, timeout)

    def wait_for_vm_ip_addresses(self, vm_name, networks, timeout=DEFAULT_TIMEOUT):
        """Wait for VM to get IP addresses"""
        logging(f'Waiting for VM {vm_name} to get IP addresses')
        self.vm.wait_for_ip_addresses(vm_name, networks, timeout)

    def wait_for_vm_migration_completed(self, vm_name, target_node, timeout=DEFAULT_TIMEOUT):
        """Wait for VM migration to complete"""
        logging(f'Waiting for VM {vm_name} migration to {target_node}')
        self.vm.wait_for_migration_completed(vm_name, target_node, timeout)

    def verify_vm_on_node(self, vm_name, expected_node):
        """Verify VM is running on expected node"""
        self.vm.verify_on_node(vm_name, expected_node)

    def write_vm_data(self, vm_name, data_size_mb):
        """Write data to VM"""
        logging(f'Writing {data_size_mb}MB data to VM {vm_name}')
        return self.vm.write_data(vm_name, data_size_mb)

    def get_vm_data_checksum(self, vm_name):
        """Get checksum of data in VM"""
        logging(f'Getting data checksum for VM {vm_name}')
        return self.vm.get_data_checksum(vm_name)

    def create_vm_snapshot(self, vm_name, snapshot_name):
        """Create a snapshot of the VM"""
        logging(f'Creating snapshot {snapshot_name} for VM {vm_name}')
        self.vm.create_snapshot(vm_name, snapshot_name)

    def update_vm_disk_size(self, vm_name, disk_name, new_size, namespace=DEFAULT_NAMESPACE):
        """Update VM disk size via volumeClaimTemplates annotation."""
        self.vm.update_disk_size(vm_name, disk_name, new_size, namespace)

    def get_vm_spec(self, vm_name, field, namespace=DEFAULT_NAMESPACE):
        """Read a single field from the VM spec.
        Supported *field* values: ``"cpu_cores"``, ``"usbtablet"``.
        """
        logging(f'Getting VM {vm_name} spec field {field!r}')
        return self.vm.get_spec(vm_name, field, namespace)

    def get_vm_disk_performance(self, vm_name, disk_name, from_vmi=False,
                                namespace=DEFAULT_NAMESPACE):
        """Get a disk's cache, io and dedicatedIOThread fields."""
        return self.vm.get_disk_performance(vm_name, disk_name, from_vmi, namespace)

    def get_vm_domain_io_settings(self, vm_name, from_vmi=False,
                                  namespace=DEFAULT_NAMESPACE):
        """Get the VM-wide blockMultiQueue, ioThreadsPolicy and
        supplementalPoolThreadCount settings."""
        return self.vm.get_domain_io_settings(vm_name, from_vmi, namespace)

    def get_vm_launched_disk_driver(self, vm_name, disk_name,
                                    namespace=DEFAULT_NAMESPACE):
        """Get the libvirt driver attributes of a disk in the running domain."""
        return self.vm.get_launched_disk_driver(vm_name, disk_name, namespace)

    def update_vm_spec(self, vm_name, field, value, namespace=DEFAULT_NAMESPACE):
        """Update a single field in the VM spec.

        Supported *field* values: ``"cpu_cores"``, ``"usbtablet"``.
        Retries automatically on conflict.
        """
        logging(f'Updating VM {vm_name} spec field {field!r} to {value!r}')
        self.vm.update_spec(vm_name, field, value, namespace)

    def exec_command_in_vm(
        self, vm_name, command, username, pkey=None, network="default",
        namespace=DEFAULT_NAMESPACE, timeout=DEFAULT_TIMEOUT
    ):
        """Execute a command inside the VM's guest OS over SSH.

        SSHes into the Harvester host node currently running the VM (using
        the SSH_PRIVATE_KEY environment variable) and uses it as a jump host
        to reach the VM's guest OS.

        Returns: output (combined stdout and stderr)
        """
        logging(f'Executing command in VM {vm_name}: {command}')
        return exec_command_in_vm(
            vm_name, command, username, pkey, network, namespace, timeout
        )

    def wait_for_vm_cloudinit_done(
        self, vm_name, username, pkey=None, network="default",
        namespace=DEFAULT_NAMESPACE, timeout=DEFAULT_TIMEOUT
    ):
        """Poll `cloud-init status` inside the VM guest over SSH until it
        reports done. Returns the last output.
        """
        logging(f'Waiting for cloud-init to finish inside VM {vm_name}')
        endtime = datetime.now() + timedelta(seconds=timeout)
        output = ""
        while datetime.now() < endtime:
            output = exec_command_in_vm(
                vm_name, "cloud-init status", username, pkey, network,
                namespace, timeout
            )
            if 'done' in output:
                return output
            sleep(3)
        raise AssertionError(
            f"VM {vm_name} cloud-init did not finish within {timeout}s, "
            f"last status: {output}"
        )
