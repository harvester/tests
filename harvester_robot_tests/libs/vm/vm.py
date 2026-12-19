
"""
VM Component - delegates to CRD or REST implementation
"""
import os

from constant import HarvesterOperationStrategy, DEFAULT_NAMESPACE
from vm.rest import Rest
from vm.crd import CRD
from vm.base import Base


class VM(Base):
    """VM component - selects implementation by HARVESTER_OPERATION_STRATEGY"""
    def __init__(self):
        strategy_str = os.getenv("HARVESTER_OPERATION_STRATEGY", "crd").lower()
        if strategy_str == HarvesterOperationStrategy.REST.value:
            self.vm = Rest()
        else:
            self.vm = CRD()

    def create(self, vm_name, image_id, cpu, memory, **kwargs):
        return self.vm.create(vm_name, image_id, cpu, memory, **kwargs)

    def delete(self, vm_name):
        return self.vm.delete(vm_name)

    def list(self, namespace=DEFAULT_NAMESPACE):
        return self.vm.list(namespace)

    def start(self, vm_name):
        return self.vm.start(vm_name)

    def stop(self, vm_name):
        return self.vm.stop(vm_name)

    def restart(self, vm_name):
        return self.vm.restart(vm_name)

    def softreboot(self, vm_name):
        return self.vm.softreboot(vm_name)

    def wait_vm_condition(self, vm_name, condition_type, condition_status, timeout,
                          match_field="type"):
        return self.vm.wait_vm_condition(vm_name, condition_type, condition_status, timeout,
                                         match_field=match_field)

    def wait_for_agent_connected(self, vm_name, timeout):
        return self.vm.wait_for_agent_connected(vm_name, timeout)

    def wait_for_agent_disconnected(self, vm_name, timeout):
        return self.vm.wait_for_agent_disconnected(vm_name, timeout)

    def pause(self, vm_name):
        return self.vm.pause(vm_name)

    def unpause(self, vm_name):
        return self.vm.unpause(vm_name)

    def wait_for_paused(self, vm_name, timeout):
        return self.vm.wait_for_paused(vm_name, timeout)

    def try_get(self, vm_name):
        return self.vm.try_get(vm_name)

    def get_actions(self, vm_name):
        # Actions only exist in Harvester API responses, so always use REST
        return Rest().get_actions(vm_name)

    def try_delete(self, vm_name):
        return self.vm.try_delete(vm_name)

    def add_volume(self, vm_name, disk_name, volume_name):
        return self.vm.add_volume(vm_name, disk_name, volume_name)

    def remove_volume(self, vm_name, disk_name):
        return self.vm.remove_volume(vm_name, disk_name)

    def wait_for_volume_hotplugged(self, vm_name, disk_name, timeout):
        return self.vm.wait_for_volume_hotplugged(vm_name, disk_name, timeout)

    def wait_for_volume_unplugged(self, vm_name, disk_name, timeout):
        return self.vm.wait_for_volume_unplugged(vm_name, disk_name, timeout)

    def get_disk_names(self, vm_name):
        return self.vm.get_disk_names(vm_name)

    def migrate(self, vm_name, target_node):
        return self.vm.migrate(vm_name, target_node)

    def wait_for_running(self, vm_name, timeout):
        return self.vm.wait_for_running(vm_name, timeout)

    def wait_for_stopped(self, vm_name, timeout):
        return self.vm.wait_for_stopped(vm_name, timeout)

    def wait_for_deleted(self, vm_name, timeout):
        return self.vm.wait_for_deleted(vm_name, timeout)

    def get_status(self, vm_name):
        return self.vm.get_status(vm_name)

    def wait_for_ip_addresses(self, vm_name, networks, timeout):
        return self.vm.wait_for_ip_addresses(vm_name, networks, timeout)

    def wait_for_migration_completed(self, vm_name, target_node, timeout):
        return self.vm.wait_for_migration_completed(vm_name, target_node, timeout)

    def wait_for_migrated_away_from(self, vm_name, original_node, timeout):
        return self.vm.wait_for_migrated_away_from(vm_name, original_node, timeout)

    def verify_on_node(self, vm_name, expected_node):
        return self.vm.verify_on_node(vm_name, expected_node)

    def get_node(self, vm_name):
        return self.vm.get_node(vm_name)

    def get_annotations(self, vm_name):
        return self.vm.get_annotations(vm_name)

    def write_data(self, vm_name, data_size_mb):
        return self.vm.write_data(vm_name, data_size_mb)

    def get_data_checksum(self, vm_name):
        return self.vm.get_data_checksum(vm_name)

    def create_snapshot(self, vm_name, snapshot_name):
        return self.vm.create_snapshot(vm_name, snapshot_name)

    def cleanup(self):
        return self.vm.cleanup()

    def update_disk_size(self, vm_name, disk_name, new_size, namespace=DEFAULT_NAMESPACE):
        return self.vm.update_disk_size(vm_name, disk_name, new_size, namespace)

    def get_spec(self, vm_name, field, namespace=DEFAULT_NAMESPACE):
        return self.vm.get_spec(vm_name, field, namespace)

    def get_disk_performance(self, vm_name, disk_name, from_vmi=False,
                             namespace=DEFAULT_NAMESPACE):
        return self.vm.get_disk_performance(vm_name, disk_name, from_vmi, namespace)

    def get_domain_io_settings(self, vm_name, from_vmi=False,
                               namespace=DEFAULT_NAMESPACE):
        return self.vm.get_domain_io_settings(vm_name, from_vmi, namespace)

    def get_launched_disk_driver(self, vm_name, disk_name,
                                 namespace=DEFAULT_NAMESPACE):
        return self.vm.get_launched_disk_driver(vm_name, disk_name, namespace)

    def update_spec(self, vm_name, field, value, namespace=DEFAULT_NAMESPACE):
        return self.vm.update_spec(vm_name, field, value, namespace)

    # VM network (NAD) changes
    def try_update_network(self, vm_name, nic_name, network_name,
                           namespace=DEFAULT_NAMESPACE):
        return self.vm.try_update_network(vm_name, nic_name, network_name, namespace)

    def get_conditions(self, vm_name, from_vmi=False, namespace=DEFAULT_NAMESPACE):
        return self.vm.get_conditions(vm_name, from_vmi, namespace)

    def get_vmi_networks(self, vm_name, namespace=DEFAULT_NAMESPACE):
        return self.vm.get_vmi_networks(vm_name, namespace)

    def get_vmi_interface_macs(self, vm_name, namespace=DEFAULT_NAMESPACE):
        return self.vm.get_vmi_interface_macs(vm_name, namespace)

    def list_migrations(self, vm_name, namespace=DEFAULT_NAMESPACE):
        return self.vm.list_migrations(vm_name, namespace)

    def wait_for_new_migration(self, vm_name, known, name_prefix, timeout,
                               namespace=DEFAULT_NAMESPACE):
        return self.vm.wait_for_new_migration(vm_name, known, name_prefix, timeout,
                                              namespace)

    def wait_for_no_new_migration(self, vm_name, known, duration,
                                  namespace=DEFAULT_NAMESPACE):
        return self.vm.wait_for_no_new_migration(vm_name, known, duration, namespace)

    def wait_for_migration_phase(self, migration_name, phase, timeout,
                                 namespace=DEFAULT_NAMESPACE):
        return self.vm.wait_for_migration_phase(migration_name, phase, timeout, namespace)

    def get_launcher_network_status(self, vm_name, namespace=DEFAULT_NAMESPACE):
        return self.vm.get_launcher_network_status(vm_name, namespace)
