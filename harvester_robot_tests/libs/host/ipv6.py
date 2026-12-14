"""
Host level IPv6 checks (dual-stack IPv4-first, harvester/harvester#10755).

Host IPv6 state must follow the install-time IP family choice. The source of
truth is `install.ipfamilies` in /oem/harvester.config on each node:
  * absent / ["IPv4"]  -> IPv4-only: kernel IPv6 disabled, no global IPv6 address
  * ["IPv4", "IPv6"]   -> dual-stack: kernel IPv6 enabled, the management device has a
                          SLAAC/DHCPv6 address, node podCIDRs hold one IPv4 and one
                          IPv6 range

Every check returns a list of human readable mismatches, empty when consistent.
"""
import ipaddress

import yaml
from kubernetes import client

from utility.ssh import exec_command_on_node

NODE_INTERNAL_IP_ANNOTATION = "rke2.io/internal-ip"
HARVESTER_CONFIG = "/oem/harvester.config"
SYSCTL_DROPIN = "/etc/sysctl.d/zz-harvester-enable-ipv6.conf"
UPGRADE_OVERRIDE = "/oem/91_ipv6_sysctl.yaml"
SYSCTL_KEYS = (
    "net.ipv6.conf.all.disable_ipv6",
    "net.ipv6.conf.default.disable_ipv6",
    "net.ipv6.conf.lo.disable_ipv6",
)


def ipv6_enabled_from_config(config_text):
    """True only when install.ipfamilies contains IPv6; missing/empty means IPv4-only."""
    data = yaml.safe_load(config_text or "") or {}
    families = (data.get("install") or {}).get("ipfamilies") or []
    return "IPv6" in families


def parse_sysctl_dropin(text):
    """Parse `key = value` lines of a sysctl drop-in, ignoring comments."""
    result = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith(("#", ";")) or "=" not in line:
            continue
        key, _, value = line.partition("=")
        result[key.strip()] = value.strip()
    return result


def global_ipv6_addresses(ip_addr_output):
    """Global-scope IPv6 addresses from `ip -6 -o addr show` output."""
    found = []
    for line in ip_addr_output.splitlines():
        fields = line.split()
        if "inet6" not in fields:
            continue
        addr = ipaddress.ip_interface(fields[fields.index("inet6") + 1]).ip
        if not (addr.is_link_local or addr.is_loopback or addr.is_multicast):
            found.append(addr)
    return found


def device_for_ipv4(ip_addr_output, address):
    """Interface holding `address`, from `ip -4 -o addr show` output (None if absent).

    The management address lives on `mgmt-br`, or on the VLAN device on top of it when
    the management network is tagged, so the device cannot be hardcoded.
    """
    for line in ip_addr_output.splitlines():
        fields = line.split()
        if "inet" not in fields:
            continue
        cidr = fields[fields.index("inet") + 1]
        if ipaddress.ip_interface(cidr).ip == ipaddress.ip_address(address):
            return fields[1]
    return None


def pod_cidr_families(pod_cidrs):
    return sorted(ipaddress.ip_network(c, strict=False).version for c in pod_cidrs)


def node_ips(node):
    """Addresses from the rke2.io/internal-ip annotation, e.g. "10.0.0.5,fd00::5"."""
    raw = (node.metadata.annotations or {})[NODE_INTERNAL_IP_ANNOTATION]
    return [ipaddress.ip_address(i.strip()) for i in raw.split(",") if i.strip()]


def ssh_ip(node):
    """IPv4 address used for SSH (dual-stack nodes list IPv4 first, then IPv6)."""
    return str(next(a for a in node_ips(node) if a.version == 4))


def _nodes():
    nodes = client.CoreV1Api().list_node().items
    assert nodes, "No nodes found"
    return nodes


def _run(node, command):
    """Run a command on a node and return stripped stdout, failing on any stderr.

    Discarding stderr would turn a failed read into an empty string, which then looks
    like an IPv4-only config or an empty address list and can satisfy the assertions.
    """
    out, err = exec_command_on_node(node.metadata.name, command, host_ip=ssh_ip(node))
    assert not err.strip(), f"Failed to execute {command!r}: {err.strip()}"
    return out.strip()


def _ipv6_enabled(node):
    return ipv6_enabled_from_config(_run(node, f"sudo cat {HARVESTER_CONFIG}"))


def host_ipv6_state_failures():
    """Per node: config, sysctl runtime + drop-in, device address and NM profile agree."""
    failures = []
    for node in _nodes():
        ip = ssh_ip(node)
        name = node.metadata.name
        enabled = _ipv6_enabled(node)
        want = "0" if enabled else "1"

        # runtime kernel state
        for key in SYSCTL_KEYS:
            out = _run(node, f"sudo sysctl -n {key}")
            if out != want:
                failures.append(f"{name}: {key}={out!r}, want {want!r}")

        # persisted drop-in, rewritten on every boot (also after upgrade)
        parsed = parse_sysctl_dropin(_run(node, f"sudo cat {SYSCTL_DROPIN}"))
        for key in SYSCTL_KEYS:
            if parsed.get(key) != want:
                failures.append(f"{name}: {SYSCTL_DROPIN} {key}="
                                f"{parsed.get(key)!r}, want {want!r}")

        # the upgrade override exists only for IPv4-only nodes upgraded from 1.9;
        # it must never be left behind on a dual-stack node
        if enabled:
            out = _run(node, f"sudo test -e {UPGRADE_OVERRIDE} && echo present || true")
            if out == "present":
                failures.append(f"{name}: stale {UPGRADE_OVERRIDE} on dual-stack node")

        # management device: mgmt-br, or its VLAN device on a tagged management network
        mgmt_dev = device_for_ipv4(_run(node, "ip -4 -o addr show"), ip)
        if not mgmt_dev:
            failures.append(f"{name}: no interface holds the management address {ip}")
            continue

        addrs = global_ipv6_addresses(
            _run(node, f"ip -6 -o addr show dev {mgmt_dev} scope global"))
        if enabled and not addrs:
            failures.append(f"{name}: no global IPv6 address on {mgmt_dev}")
        if not enabled and addrs:
            failures.append(f"{name}: unexpected IPv6 {addrs} on {mgmt_dev}")

        # NetworkManager profile of the management device
        method = _run(
            node,
            "sudo nmcli -g ipv6.method connection show "
            f"\"$(sudo nmcli -t -f NAME,DEVICE connection show --active "
            f"| awk -F: '$2==\"{mgmt_dev}\"{{print $1; exit}}')\"")
        want_method = "auto" if enabled else "disabled"
        if method != want_method:
            failures.append(f"{name}: NM ipv6.method={method!r}, want {want_method!r}")

    return failures


def node_pod_cidr_failures():
    """Dual-stack nodes get one IPv4 and one IPv6 pod CIDR, IPv4-only nodes just IPv4."""
    failures = []
    for node in _nodes():
        name = node.metadata.name
        want = [4, 6] if _ipv6_enabled(node) else [4]
        families = sorted(a.version for a in node_ips(node))
        if families != want:
            failures.append(f"{name}: internal-ip annotation families={families}, "
                            f"want {want}")
        cidrs = node.spec.pod_cid_rs or []
        if pod_cidr_families(cidrs) != want:
            failures.append(f"{name}: podCIDRs={cidrs}, want families {want}")
    return failures


def ip_family_mismatch_failures():
    """All nodes must share the same IP family choice (mixed clusters are unsupported)."""
    modes = {node.metadata.name: _ipv6_enabled(node) for node in _nodes()}
    if len(set(modes.values())) == 1:
        return []
    return [f"Nodes disagree on dual-stack vs IPv4-only: {modes}"]
