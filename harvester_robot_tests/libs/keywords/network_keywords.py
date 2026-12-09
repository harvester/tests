"""
Network Keywords - creates Network() instance and delegates
Layer 3: Keyword wrappers for Robot Framework
"""
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../')))  # noqa E402
import shlex  # noqa E402
import time  # noqa E402
from kubernetes import client  # noqa E402
from utility.utility import logging  # noqa E402
from utility.ssh import exec_command_on_host  # noqa E402
from network import Network  # noqa E402

# The kernel reports an unknown link speed as -1 (SPEED_UNKNOWN); some
# drivers print it unsigned. The network controller omits `speed` then.
SPEED_UNKNOWN_UNSIGNED = 4294967295


def _expected_link_speed(raw):
    """Return the speed (Mb/s) the network controller is expected to report
    for a raw /sys/class/net/<link>/speed value, or None when it must omit it.
    """
    try:
        speed = int(str(raw).strip())
    except ValueError:
        return None
    if speed <= 0 or speed >= SPEED_UNKNOWN_UNSIGNED:
        return None
    return speed


def _read_host_link_speeds(node_name, link_names):
    """Read /sys/class/net/<link>/speed for each link on a host node.

    Returns:
        dict: link name -> raw speed string ('' when the file can't be read)
    """
    script = "; ".join(
        f"printf '%s=' {shlex.quote(n)}; "
        f"cat /sys/class/net/{shlex.quote(n)}/speed 2>/dev/null || echo"
        for n in link_names
    )
    exit_status, out, err = exec_command_on_host(node_name, script)
    if exit_status != 0:
        raise AssertionError(
            f"Failed to read link speeds on {node_name} "
            f"(exit {exit_status}): {err}"
        )
    speeds = {}
    for line in out.splitlines():
        if "=" in line:
            name, value = line.split("=", 1)
            speeds[name] = value.strip()
    return speeds


class network_keywords:
    """Network keyword wrapper - creates Network component and delegates"""

    def __init__(self):
        """Initialize network keywords with lazy loading"""
        self._network = None

    @property
    def network(self):
        """Lazy initialize network to allow API client setup first"""
        if self._network is None:
            self._network = Network()
        return self._network

    # Cluster Network Operations
    def create_cluster_network(self, name):
        """
        Create cluster network.

        Args:
            name: Cluster network name

        Returns:
            dict: Cluster network data
        """
        logging(f"Creating cluster network: {name}")
        return self.network.create_cluster_network(name)

    def delete_cluster_network(self, name):
        """
        Delete cluster network.

        Args:
            name: Cluster network name
        """
        logging(f"Deleting cluster network: {name}")
        self.network.delete_cluster_network(name)

    def create_vlan_config(self, name, cluster_network, nic):
        """
        Create VLAN config to bind NIC to cluster network.

        Args:
            name: VLAN config name
            cluster_network: Cluster network name
            nic: NIC name (e.g., eno50)

        Returns:
            dict: VLAN config data
        """
        logging(f"Creating VLAN config: {name}")
        return self.network.create_vlan_config(name, cluster_network, nic)

    def delete_vlan_config(self, name):
        """
        Delete VLAN config.

        Args:
            name: VLAN config name
        """
        logging(f"Deleting VLAN config: {name}")
        self.network.delete_vlan_config(name)

    def wait_for_cluster_network_ready(self, name, timeout=120):
        """
        Wait for cluster network to become ready.

        Args:
            name: Cluster network name
            timeout: Wait timeout in seconds

        Returns:
            dict: Cluster network data when ready
        """
        logging(f"Waiting for cluster network {name} to be ready")
        return self.network.wait_for_cluster_network_ready(
            name, int(timeout)
        )

    # VLAN Network Operations
    def create_vlan_network(self, name, vlan_id, cluster_network):
        """
        Create VLAN network.

        Args:
            name: Network name
            vlan_id: VLAN ID
            cluster_network: Cluster network name

        Returns:
            dict: Network data
        """
        logging(f"Creating VLAN network: {name}")
        return self.network.create_vlan_network(
            name, vlan_id, cluster_network
        )

    def delete_vlan_network(self, name):
        """
        Delete VLAN network.

        Args:
            name: Network name
        """
        logging(f"Deleting VLAN network: {name}")
        self.network.delete_vlan_network(name)

    # IP Pool Operations
    def get_ip_pool(self, name):
        """
        Get IP pool by name.

        Args:
            name: IP pool name

        Returns:
            dict or None: IP pool data, or None if not found
        """
        logging(f"Getting IP pool: {name}")
        return self.network.get_ip_pool(name)

    def create_ip_pool(self, name, subnet, start_ip, end_ip, network_id,
                       gateway):
        """
        Create IP pool.

        Args:
            name: IP pool name
            subnet: Subnet CIDR
            start_ip: Start IP address
            end_ip: End IP address
            network_id: Network ID
            gateway: Gateway IP address

        Returns:
            dict: IP pool data
        """
        logging(f"Creating IP pool: {name}")
        return self.network.create_ip_pool(
            name, subnet, start_ip, end_ip, network_id, gateway
        )

    def delete_ip_pool(self, name):
        """
        Delete IP pool.

        Args:
            name: IP pool name
        """
        logging(f"Deleting IP pool: {name}")
        self.network.delete_ip_pool(name)

    # Link Monitor Operations
    def get_link_monitor_link_status(self, name):
        """
        Get the per-node link status of a LinkMonitor.

        Args:
            name: LinkMonitor name ("nic", "mgmt", or a cluster network name)

        Returns:
            dict: node name -> list of link status dicts
        """
        lm = self.network.get_link_monitor(name)
        return (lm.get("status") or {}).get("linkStatus") or {}

    def verify_link_monitor_speeds_match_hosts(self, name, *link_names,
                                               timeout=120):
        """
        Verify that the `speed` the LinkMonitor reports for each link equals
        the speed the kernel reports in /sys/class/net/<link>/speed on that
        node, and that `speed` is omitted when the kernel reports it as
        unknown (-1, for example a link without carrier, or a virtual NIC
        that reports no speed). Retries until `timeout`, because the agent
        updates the status asynchronously.

        Args:
            name: LinkMonitor name
            link_names: optional link names to check; all links when empty
            timeout: seconds to wait for the status to match

        Returns:
            list: checked entries as "node/link=speed" strings
        """
        timeout = int(timeout)
        live_nodes = {n.metadata.name for n in client.CoreV1Api().list_node().items}
        deadline = time.time() + timeout
        mismatches = []
        while True:
            mismatches, checked = [], []
            found = set()
            for node, links in self.get_link_monitor_link_status(name).items():
                # The link monitor keeps entries of deleted nodes
                if node not in live_nodes:
                    continue
                links = [lk for lk in links
                         if not link_names or lk.get("name") in link_names]
                if not links:
                    continue
                host = _read_host_link_speeds(
                    node, [lk["name"] for lk in links]
                )
                for lk in links:
                    found.add(lk["name"])
                    expected = _expected_link_speed(host.get(lk["name"], ""))
                    reported = lk.get("speed")
                    checked.append(f"{node}/{lk['name']}={reported}")
                    if reported != expected:
                        mismatches.append(
                            f"{node}/{lk['name']}: link monitor speed="
                            f"{reported}, host sysfs speed="
                            f"{host.get(lk['name'])!r} (expected {expected})"
                        )
            for missing in set(link_names) - found:
                mismatches.append(f"link {missing} not found in link monitor {name}")
            if checked and not mismatches:
                logging(f"Link monitor {name} speeds match the hosts: {checked}")
                return checked
            if time.time() > deadline:
                break
            time.sleep(5)
        raise AssertionError(
            f"Link monitor {name} speeds don't match the hosts after "
            f"{timeout}s: {mismatches or 'no links found'}"
        )
