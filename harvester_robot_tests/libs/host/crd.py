"""
Host CRD Implementation
Uses Kubernetes Node resources for host/node operations
"""
import time
from kubernetes import client
from kubernetes.client.rest import ApiException
from kubernetes.utils import parse_quantity
from crd import get_cr, patch_cr, create_cr, delete_cr, list_cr
from utility.utility import logging, get_retry_count_and_interval
from constant import (
    DEFAULT_TIMEOUT_SHORT, DEFAULT_TIMEOUT,
    LONGHORN_API_GROUP, LONGHORN_API_VERSION, LONGHORN_NAMESPACE
)
from host.base import Base


class CRD(Base):
    """
    Host CRD implementation
    """

    def __init__(self):
        self.core_api = client.CoreV1Api()
        self.custom_api = client.CustomObjectsApi()
        self.retry_count, self.retry_interval = get_retry_count_and_interval()
        self.lh_nodes_parameters = {
            "group": LONGHORN_API_GROUP,
            "version": LONGHORN_API_VERSION,
            "plural": "nodes",
            "namespace": LONGHORN_NAMESPACE
        }

    def list_nodes(self):
        """List all nodes in the cluster"""
        try:
            nodes = self.core_api.list_node()

            result = []
            for node in nodes.items:
                result.append({
                    'name': node.metadata.name,
                    'labels': node.metadata.labels or {},
                    'annotations': node.metadata.annotations or {},
                    'creation_time': node.metadata.creation_timestamp.isoformat() if node.metadata.creation_timestamp else '',      # NOQA
                    'status': self._extract_node_status(node)
                })

            return result
        except ApiException as e:
            logging(f"Failed to list nodes: {e}")
            raise

    def get_node_count(self):
        """Get total number of nodes in the cluster"""
        try:
            nodes = self.core_api.list_node()
            count = len(nodes.items)
            logging(f"Total nodes in cluster: {count}")
            return count
        except ApiException as e:
            logging(f"Failed to get node count: {e}")
            raise

    def get_node(self, node_name):
        """Get specific node details"""
        try:
            node = self.core_api.read_node(name=node_name)

            return {
                'name': node.metadata.name,
                'labels': node.metadata.labels or {},
                'annotations': node.metadata.annotations or {},
                'creation_time': node.metadata.creation_timestamp.isoformat() if node.metadata.creation_timestamp else '',      # NOQA
                'status': self._extract_node_status(node)
            }
        except ApiException as e:
            logging(f"Failed to get node {node_name}: {e}")
            raise

    def get_node_by_index(self, index):
        """Get node name by index"""
        nodes = self.list_nodes()

        if index >= len(nodes):
            raise ValueError(f"Node index {index} out of range (total nodes: {len(nodes)})")

        return nodes[index]['name']

    def get_worker_nodes(self):
        """Get all worker node names"""
        nodes = self.list_nodes()

        worker_nodes = []
        for node in nodes:
            labels = node['labels']
            # Check if node is NOT a control-plane node
            is_control_plane = (
                'node-role.kubernetes.io/control-plane' in labels or
                'node-role.kubernetes.io/master' in labels
            )
            if not is_control_plane:
                worker_nodes.append(node['name'])

        return worker_nodes

    def get_control_plane_nodes(self):
        """Get all control-plane node names"""
        nodes = self.list_nodes()

        control_nodes = []
        for node in nodes:
            labels = node['labels']
            # Check if node is a control-plane node
            is_control_plane = (
                'node-role.kubernetes.io/control-plane' in labels or
                'node-role.kubernetes.io/master' in labels
            )
            if is_control_plane:
                control_nodes.append(node['name'])

        return control_nodes

    def get_witness_nodes(self):
        """Get all witness node names"""
        nodes = self.list_nodes()

        witness_nodes = []
        for node in nodes:
            labels = node['labels']
            is_witness_node = (
                'node-role.harvesterhci.io/witness' in labels
            )
            if is_witness_node:
                witness_nodes.append(node['name'])

        return witness_nodes

    def get_standard_nodes(self):
        """Get all standard (non-witness) nodes names"""
        nodes = self.list_nodes()

        standard_nodes = []
        for node in nodes:
            labels = node['labels']
            is_witness_node = (
                'node-role.harvesterhci.io/witness' in labels
            )
            if not is_witness_node:
                standard_nodes.append(node['name'])

        return standard_nodes

    def get_node_status(self, node_name):
        """Get node status"""
        node_info = self.get_node(node_name)
        return node_info['status']

    def is_node_ready(self, node_name):
        """Check if node is in Ready state"""
        status = self.get_node_status(node_name)
        return status.get('ready', False)

    def wait_for_node_ready(self, node_name, timeout=DEFAULT_TIMEOUT_SHORT):
        """Wait for node to become ready"""
        endtime = time.time() + timeout

        while time.time() < endtime:
            if self.is_node_ready(node_name):
                logging(f"Node {node_name} is ready")
                return True

            logging(f"Waiting for node {node_name} to be ready...")
            time.sleep(5)

        raise AssertionError(f"Node {node_name} did not become ready within {timeout}s")

    def cordon_node(self, node_name):
        """Cordon a node (mark as unschedulable)"""
        try:
            # Patch node to set spec.unschedulable=true
            body = {
                "spec": {
                    "unschedulable": True
                }
            }

            self.core_api.patch_node(name=node_name, body=body)
            logging(f"Node {node_name} cordoned successfully")
        except ApiException as e:
            logging(f"Failed to cordon node {node_name}: {e}")
            raise

    def uncordon_node(self, node_name):
        """Uncordon a node (mark as schedulable)"""
        try:
            # Patch node to set spec.unschedulable=false
            body = {
                "spec": {
                    "unschedulable": False
                }
            }

            self.core_api.patch_node(name=node_name, body=body)
            logging(f"Node {node_name} uncordoned successfully")
        except ApiException as e:
            logging(f"Failed to uncordon node {node_name}: {e}")
            raise

    def drain_node(self, node_name, force=False, timeout=DEFAULT_TIMEOUT):
        """
        Drain a node (evict all pods)
        Note: This requires kubectl drain or manual pod eviction
        """
        logging(f"Draining node {node_name}")

        # First cordon the node
        self.cordon_node(node_name)

        # Get all pods on the node
        try:
            pods = self.core_api.list_pod_for_all_namespaces(
                field_selector=f'spec.nodeName={node_name}'
            )

            # Evict each pod (except DaemonSet pods if force=False)
            for pod in pods.items:
                owner_refs = pod.metadata.owner_references or []
                is_daemonset = any(ref.kind == 'DaemonSet' for ref in owner_refs)

                if is_daemonset and not force:
                    logging(f"Skipping DaemonSet pod {pod.metadata.name}")
                    continue

                # Delete the pod
                try:
                    self.core_api.delete_namespaced_pod(
                        name=pod.metadata.name,
                        namespace=pod.metadata.namespace
                    )
                    logging(f"Deleted pod {pod.metadata.namespace}/{pod.metadata.name}")
                except ApiException as e:
                    if e.status != 404:
                        logging(f"Error deleting pod: {e}")

            logging(f"Node {node_name} drained successfully")
        except ApiException as e:
            logging(f"Error during node drain: {e}")
            raise

    def add_node_label(self, node_name, key, value):
        """Add label to a node"""
        try:
            # Get current node
            node = self.core_api.read_node(name=node_name)

            # Add label
            if node.metadata.labels is None:
                node.metadata.labels = {}
            node.metadata.labels[key] = value

            # Patch node
            body = {
                "metadata": {
                    "labels": node.metadata.labels
                }
            }

            self.core_api.patch_node(name=node_name, body=body)
            logging(f"Added label {key}={value} to node {node_name}")
        except ApiException as e:
            logging(f"Failed to add label to node {node_name}: {e}")
            raise

    def remove_node_label(self, node_name, key):
        """Remove label from a node"""
        try:
            # Get current node
            node = self.core_api.read_node(name=node_name)

            # Remove label
            if node.metadata.labels and key in node.metadata.labels:
                del node.metadata.labels[key]

                # Patch node
                body = {
                    "metadata": {
                        "labels": node.metadata.labels
                    }
                }

                self.core_api.patch_node(name=node_name, body=body)
                logging(f"Removed label {key} from node {node_name}")
        except ApiException as e:
            logging(f"Failed to remove label from node {node_name}: {e}")
            raise

    def get_node_capacity(self, node_name):
        """Get node resource capacity"""
        try:
            node = self.core_api.read_node(name=node_name)

            capacity = node.status.capacity or {}
            allocatable = node.status.allocatable or {}

            return {
                'capacity': {
                    'cpu': capacity.get('cpu', '0'),
                    'memory': capacity.get('memory', '0'),
                    'storage': capacity.get('ephemeral-storage', '0'),
                    'pods': capacity.get('pods', '0')
                },
                'allocatable': {
                    'cpu': allocatable.get('cpu', '0'),
                    'memory': allocatable.get('memory', '0'),
                    'storage': allocatable.get('ephemeral-storage', '0'),
                    'pods': allocatable.get('pods', '0')
                }
            }
        except ApiException as e:
            logging(f"Failed to get node capacity: {e}")
            raise

    def get_node_resource_utilization(self, node_name):
        """Return a node's CPU/memory utilization as the descheduler computes it.

        The descheduler's LowNodeUtilization strategy is *requests*-based by
        default (Harvester does not enable metricsUtilization), so utilization is
        the sum of the resource requests of all non-terminal pods on the node,
        expressed as a percentage of the node's allocatable. Reading actual usage
        from metrics-server would not match what the descheduler acts on.

        Returns:
            dict with allocatable/requested/available absolutes plus the
            cpu_percent and memory_percent the descheduler compares to its
            thresholds.
        """
        node = self.core_api.read_node(name=node_name)
        allocatable = node.status.allocatable or {}
        cpu_allocatable = float(parse_quantity(allocatable.get('cpu', '0')))
        memory_allocatable = float(parse_quantity(allocatable.get('memory', '0')))

        pods = self.core_api.list_pod_for_all_namespaces(
            field_selector=f'spec.nodeName={node_name}'
        )

        cpu_requested = 0.0
        memory_requested = 0.0
        for pod in pods.items:
            # Succeeded/Failed pods have released their resources
            if pod.status and pod.status.phase in ('Succeeded', 'Failed'):
                continue
            for container in pod.spec.containers or []:
                requests = (container.resources.requests or {}) if container.resources else {}
                cpu_requested += float(parse_quantity(requests.get('cpu', '0')))
                memory_requested += float(parse_quantity(requests.get('memory', '0')))

        cpu_percent = (cpu_requested / cpu_allocatable * 100) if cpu_allocatable else 0.0
        memory_percent = (
            (memory_requested / memory_allocatable * 100) if memory_allocatable else 0.0
        )

        utilization = {
            'name': node_name,
            'cpu_allocatable': cpu_allocatable,
            'memory_allocatable': memory_allocatable,
            'cpu_requested': cpu_requested,
            'memory_requested': memory_requested,
            'cpu_available': max(cpu_allocatable - cpu_requested, 0.0),
            'memory_available': max(memory_allocatable - memory_requested, 0.0),
            'cpu_percent': cpu_percent,
            'memory_percent': memory_percent,
        }
        logging(
            f"Node {node_name} utilization (requests-based): "
            f"cpu={cpu_percent:.1f}% memory={memory_percent:.1f}%"
        )
        return utilization

    def get_node_vms(self, node_name):
        """
        Get all VMs running on a specific node
        Note: This requires querying VirtualMachine CRs
        """
        from crd import list_cr
        from constant import KUBEVIRT_API_GROUP, KUBEVIRT_API_VERSION, VIRTUALMACHINE_PLURAL

        try:
            # List all VMs
            vms = list_cr(
                group=KUBEVIRT_API_GROUP,
                version=KUBEVIRT_API_VERSION,
                namespace='',  # All namespaces
                plural=VIRTUALMACHINE_PLURAL
            )

            node_vms = []
            for vm in vms.get('items', []):
                vm_node = vm.get('status', {}).get('nodeName')
                if vm_node == node_name:
                    node_vms.append({
                        'name': vm['metadata']['name'],
                        'namespace': vm['metadata']['namespace'],
                        'phase': vm.get('status', {}).get('phase', 'Unknown')
                    })

            return node_vms
        except Exception as e:
            logging(f"Failed to get VMs on node {node_name}: {e}")
            return []

    def cleanup(self):
        """Clean up host test artifacts"""
        logging('Cleaning up host test artifacts')
        # Could remove test labels, uncordon nodes, etc.

    def _extract_node_status(self, node):
        """Extract and format node status"""
        conditions = node.status.conditions or []

        # Find Ready condition
        ready_condition = None
        for condition in conditions:
            if condition.type == 'Ready':
                ready_condition = condition
                break

        return {
            'ready': ready_condition.status == 'True' if ready_condition else False,
            'ready_reason': ready_condition.reason if ready_condition else '',
            'ready_message': ready_condition.message if ready_condition else '',
            'conditions': [
                {
                    'type': c.type,
                    'status': c.status,
                    'reason': c.reason or '',
                    'message': c.message or ''
                }
                for c in conditions
            ],
            'addresses': [
                {'type': addr.type, 'address': addr.address}
                for addr in (node.status.addresses or [])
            ],
            'capacity': dict(node.status.capacity or {}),
            'allocatable': dict(node.status.allocatable or {}),
            'node_info': {
                'architecture': node.status.node_info.architecture if node.status.node_info else '',    # NOQA
                'kernel_version': node.status.node_info.kernel_version if node.status.node_info else '',    # NOQA
                'os_image': node.status.node_info.os_image if node.status.node_info else '',
                'container_runtime': node.status.node_info.container_runtime_version if node.status.node_info else ''   # NOQA
            }
        }

    # Longhorn Node
    def get_lh_node(self, node_name):
        """Get Longhorn Node CR for a specific node
        Note: This is a Longhorn-specific resource that represents the node in Longhorn's context
        """
        try:
            return get_cr(
                **self.lh_nodes_parameters,
                name=node_name
            )
        except ApiException as e:
            if e.status == 404:
                logging(f"Can not find LH node {LONGHORN_NAMESPACE}/{node_name}", level='WARNING')
                return None
            raise Exception(f"Fail to get LH node {LONGHORN_NAMESPACE}/{node_name}: {e}")

    def add_lh_node_disk_tag(self, node_name, disk_name, tag):
        lh_node = self.get_lh_node(node_name)
        if not lh_node:
            raise Exception(f"Longhorn node {LONGHORN_NAMESPACE}/{node_name} not found")

        disks = lh_node.get("spec", {}).get("disks", {})
        if disk_name not in disks:
            raise Exception(
                f"Disk {disk_name} not found on Longhorn node {LONGHORN_NAMESPACE}/{node_name}"
            )

        tags = disks.get(disk_name, {}).get("tags", [])
        if tag in tags:
            return lh_node

        patch_body = {
            "spec": {
                "disks": {
                    disk_name: {
                        "tags": tags + [tag]
                    }
                }
            }
        }

        try:
            patch_cr(
                **self.lh_nodes_parameters,
                name=node_name,
                body=patch_body
            )
        except ApiException as e:
            raise Exception(
                f"Failed to tag {tag} on {LONGHORN_NAMESPACE}/{node_name} disk {disk_name}: {e}"
            )

        return self.get_lh_node(node_name)

    def remove_lh_node_disk_tag(self, node_name, disk_name, tag):
        lh_node = self.get_lh_node(node_name)
        if not lh_node:
            raise Exception(f"Longhorn node {LONGHORN_NAMESPACE}/{node_name} not found")

        disks = lh_node.get("spec", {}).get("disks", {})
        if disk_name not in disks:
            raise Exception(
                f"Disk {disk_name} not found on Longhorn node {LONGHORN_NAMESPACE}/{node_name}"
            )

        tags = disks.get(disk_name, {}).get("tags", [])
        if tag not in tags:
            return lh_node

        patch_body = {
            "spec": {
                "disks": {
                    disk_name: {
                        "tags": [existing for existing in tags if existing != tag]
                    }
                }
            }
        }

        try:
            patch_cr(
                **self.lh_nodes_parameters,
                name=node_name,
                body=patch_body
            )
        except ApiException as e:
            raise Exception(
                f"Failed to untag {tag} on {LONGHORN_NAMESPACE}/{node_name} disk {disk_name}: {e}"
            )

        return self.get_lh_node(node_name)

    # Host removal
    def delete_node(self, node_name):
        """Delete the Kubernetes node of a host, as Hosts > Delete does"""
        try:
            self.core_api.delete_node(name=node_name)
            logging(f"Requested deletion of node {node_name}")
        except ApiException as e:
            if e.status != 404:
                raise

    def node_exists(self, node_name):
        try:
            self.core_api.read_node(name=node_name)
            return True
        except ApiException as e:
            if e.status == 404:
                return False
            raise

    def is_node_being_deleted(self, node_name):
        """True if the node still exists and has a deletion timestamp"""
        try:
            node = self.core_api.read_node(name=node_name)
        except ApiException as e:
            if e.status == 404:
                return False
            raise
        return node.metadata.deletion_timestamp is not None

    def _update_node_finalizers(self, node_name, add=None, remove=None):
        """Add or remove one finalizer, with optimistic locking on resourceVersion"""
        for _ in range(self.retry_count):
            try:
                node = self.core_api.read_node(name=node_name)
            except ApiException as e:
                if e.status == 404:
                    return
                raise
            finalizers = list(node.metadata.finalizers or [])
            if add and add not in finalizers:
                finalizers.append(add)
            elif remove and remove in finalizers:
                finalizers.remove(remove)
            else:
                return
            body = {"metadata": {
                "finalizers": finalizers,
                "resourceVersion": node.metadata.resource_version
            }}
            try:
                self.core_api.patch_node(name=node_name, body=body)
                return
            except ApiException as e:
                if e.status == 404:
                    return
                if e.status != 409:
                    raise
            time.sleep(self.retry_interval)
        raise AssertionError(f"Failed to update the finalizers of node {node_name}")

    def add_node_finalizer(self, node_name, finalizer):
        self._update_node_finalizers(node_name, add=finalizer)

    def remove_node_finalizer(self, node_name, finalizer):
        self._update_node_finalizers(node_name, remove=finalizer)

    def list_lh_nodes(self):
        return list_cr(**self.lh_nodes_parameters).get("items", [])

    def set_lh_node_eviction_requested(self, node_name, requested):
        patch_cr(
            **self.lh_nodes_parameters,
            name=node_name,
            body={"spec": {"evictionRequested": bool(requested)}}
        )

    def count_lh_node_replicas_and_engines(self, node_name):
        """Count the Longhorn replicas and engines scheduled on a node"""
        counts = {}
        for plural in ("replicas", "engines"):
            items = list_cr(
                group=LONGHORN_API_GROUP, version=LONGHORN_API_VERSION,
                namespace=LONGHORN_NAMESPACE, plural=plural
            ).get("items", [])
            counts[plural] = len([
                item for item in items
                if item.get("spec", {}).get("nodeID") == node_name
            ])
        return counts

    def create_lh_node(self, node_name):
        """Create a Longhorn node without disks for a host that does not exist"""
        body = {
            "apiVersion": f"{LONGHORN_API_GROUP}/{LONGHORN_API_VERSION}",
            "kind": "Node",
            "metadata": {"name": node_name, "namespace": LONGHORN_NAMESPACE},
            "spec": {"name": node_name, "allowScheduling": True, "disks": {}, "tags": []}
        }
        return create_cr(
            group=LONGHORN_API_GROUP, version=LONGHORN_API_VERSION,
            namespace=LONGHORN_NAMESPACE, plural="nodes", body=body
        )

    def delete_lh_node(self, node_name):
        """Delete a Longhorn node. Longhorn only allows it with scheduling disabled."""
        lh_node = self.get_lh_node(node_name)
        if not lh_node:
            return
        try:
            if lh_node.get("spec", {}).get("allowScheduling", True):
                patch_cr(
                    **self.lh_nodes_parameters,
                    name=node_name,
                    body={"spec": {"allowScheduling": False}}
                )
            delete_cr(**self.lh_nodes_parameters, name=node_name)
        except ApiException as e:
            if e.status != 404:
                raise
