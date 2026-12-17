"""
Host level utilities: run commands on a Harvester node through the Kubernetes API (no SSH),
and check the host IPv6 state against the install-time IP family choice
(dual-stack IPv4-first, harvester/harvester#10755).

Source of truth for the IP family choice is `install.ipfamilies` in
/oem/harvester.config on each node:
  * absent / ["IPv4"]  -> IPv4-only: kernel IPv6 disabled, no global IPv6 address
  * ["IPv4", "IPv6"]   -> dual-stack: kernel IPv6 enabled, the management device has a
                          SLAAC/DHCPv6 address, node podCIDRs hold one IPv4 and one
                          IPv6 range

Every check returns a list of human readable mismatches, empty when consistent.
"""
import ipaddress
import os
import time

import yaml
from kubernetes import client
from kubernetes.client.rest import ApiException
from kubernetes.stream import stream

from constant import DEFAULT_NAMESPACE
from utility.utility import get_retry_count_and_interval

HOST_POD_IMAGE = os.getenv("WORKLOAD_POD_IMAGE", "busybox:1.36.1")
NODE_INTERNAL_IP_ANNOTATION = "rke2.io/internal-ip"
HARVESTER_CONFIG = "/oem/harvester.config"
SYSCTL_DROPIN = "/etc/sysctl.d/zz-harvester-enable-ipv6.conf"
UPGRADE_OVERRIDE = "/oem/91_ipv6_sysctl.yaml"
SYSCTL_KEYS = (
    "net.ipv6.conf.all.disable_ipv6",
    "net.ipv6.conf.default.disable_ipv6",
    "net.ipv6.conf.lo.disable_ipv6",
)


def exec_command_on_host(node_name, command):
    """Run a command in the host namespaces of node_name via a transient
    privileged hostPID pod (nsenter into PID 1), and return stdout."""
    core_api = client.CoreV1Api()
    pod_name = f"host-probe-{int(time.time() * 1000) % 1000000}"
    body = {
        "apiVersion": "v1",
        "kind": "Pod",
        "metadata": {
            "name": pod_name,
            "namespace": DEFAULT_NAMESPACE,
            "labels": {"app": "harvester-e2e-host-probe"},
        },
        "spec": {
            "nodeName": node_name,
            "restartPolicy": "Never",
            "hostPID": True,
            "terminationGracePeriodSeconds": 0,
            "tolerations": [{"operator": "Exists"}],
            "containers": [{
                "name": "probe",
                "image": HOST_POD_IMAGE,
                "command": ["sh", "-c", "sleep 300"],
                "securityContext": {"privileged": True,
                                    "runAsUser": 0},
            }],
        },
    }
    core_api.create_namespaced_pod(
        namespace=DEFAULT_NAMESPACE, body=body)
    try:
        retry_count, retry_interval = get_retry_count_and_interval()
        for _ in range(retry_count):
            pod = core_api.read_namespaced_pod(
                name=pod_name, namespace=DEFAULT_NAMESPACE)
            if pod.status and pod.status.phase == "Running":
                break
            time.sleep(retry_interval)
        else:
            raise AssertionError(
                f"Host probe pod on {node_name} did not start")
        resp = stream(
            core_api.connect_get_namespaced_pod_exec,
            pod_name, DEFAULT_NAMESPACE,
            command=["nsenter", "-t", "1", "-m", "-u", "-i", "-n",
                     "--", "sh", "-c", command],
            stderr=True, stdin=False, stdout=True, tty=False,
            _preload_content=False)
        stdout = []
        while resp.is_open():
            resp.update(timeout=5)
            if resp.peek_stdout():
                stdout.append(resp.read_stdout())
            if resp.peek_stderr():
                resp.read_stderr()
        resp.close()
        return "".join(stdout).strip()
    finally:
        try:
            core_api.delete_namespaced_pod(
                name=pod_name, namespace=DEFAULT_NAMESPACE,
                grace_period_seconds=0)
        except ApiException:
            pass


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


def management_ipv4(node):
    """IPv4 address of the node (dual-stack nodes list IPv4 first, then IPv6)."""
    return str(next(a for a in node_ips(node) if a.version == 4))


def parse_sections(output):
    """Split the output of `host_script` into {name: (exit_code, text)}."""
    sections = {}
    name, lines = None, []
    for line in output.splitlines():
        if line.startswith("@@rc=") and name is not None:
            sections[name] = (int(line[len("@@rc="):]), "\n".join(lines).strip())
            name, lines = None, []
        elif line.startswith("@@"):
            name, lines = line[2:], []
        elif name is not None:
            lines.append(line)
    return sections


def host_script(node_name, commands):
    """Run named commands on a node in a single host probe, one pod for all of them.

    Returns {name: (exit_code, stdout)}. A missing section means the command did not run.
    """
    script = "\n".join(f'echo "@@{name}"; {cmd}; echo "@@rc=$?"'
                       for name, cmd in commands.items())
    return parse_sections(exec_command_on_host(node_name, script))


def _nodes():
    nodes = client.CoreV1Api().list_node().items
    assert nodes, "No nodes found"
    return nodes


def _ipv6_enabled(node):
    result = host_script(node.metadata.name, {"config": f"cat {HARVESTER_CONFIG}"})
    rc, text = result.get("config", (1, ""))
    assert rc == 0, f"{node.metadata.name}: cannot read {HARVESTER_CONFIG}: {text}"
    return ipv6_enabled_from_config(text)


def _read(facts, name, section):
    """(stdout, failures) of one section of a host script; stdout is None on failure."""
    rc, text = facts.get(section, (1, ""))
    if rc != 0:
        return None, [f"{name}: command {section!r} failed (exit {rc}) {text}".strip()]
    return text, []


def _sysctl_failures(name, facts, want):
    """Runtime kernel state of every IPv6 sysctl key."""
    failures = []
    for i, key in enumerate(SYSCTL_KEYS):
        out, errors = _read(facts, name, f"sysctl{i}")
        failures += errors
        if out is not None and out != want:
            failures.append(f"{name}: {key}={out!r}, want {want!r}")
    return failures


def _dropin_failures(name, facts, want):
    """Persisted drop-in, rewritten on every boot (also after upgrade)."""
    text, failures = _read(facts, name, "dropin")
    parsed = parse_sysctl_dropin(text or "")
    for key in SYSCTL_KEYS:
        if parsed.get(key) != want:
            failures.append(f"{name}: {SYSCTL_DROPIN} {key}={parsed.get(key)!r}, want {want!r}")
    return failures


def _override_failures(name, facts, enabled):
    """The upgrade override exists only for IPv4-only nodes upgraded from 1.9; it must
    never be left behind on a dual-stack node (exit 1 means absent)."""
    if enabled and facts.get("override", (1, ""))[1] == "present":
        return [f"{name}: stale {UPGRADE_OVERRIDE} on dual-stack node"]
    return []


def _device_failures(name, mgmt_dev, enabled):
    """Global IPv6 address and NetworkManager profile of the management device."""
    device = host_script(name, {
        "ip6": f"ip -6 -o addr show dev {mgmt_dev} scope global",
        "nm": ("nmcli -g ipv6.method connection show \"$(nmcli -t -f NAME,DEVICE connection "
               f"show --active | awk -F: '$2==\"{mgmt_dev}\"{{print $1; exit}}')\""),
    })
    failures = []

    text, errors = _read(device, name, "ip6")
    failures += errors
    if text is not None:
        addrs = global_ipv6_addresses(text)
        if enabled and not addrs:
            failures.append(f"{name}: no global IPv6 address on {mgmt_dev}")
        if not enabled and addrs:
            failures.append(f"{name}: unexpected IPv6 {addrs} on {mgmt_dev}")

    rc, method = device.get("nm", (1, ""))
    want_method = "auto" if enabled else "disabled"
    if rc != 0 or method != want_method:
        failures.append(f"{name}: NM ipv6.method={method!r} (exit {rc}), want {want_method!r}")
    return failures


def _check_node_state(node, enabled):
    name = node.metadata.name
    want = "0" if enabled else "1"

    # all independent reads of the node in one probe
    commands = {f"sysctl{i}": f"sysctl -n {key}" for i, key in enumerate(SYSCTL_KEYS)}
    commands["dropin"] = f"cat {SYSCTL_DROPIN}"
    commands["override"] = f"test -e {UPGRADE_OVERRIDE} && echo present"
    commands["ip4"] = "ip -4 -o addr show"
    facts = host_script(name, commands)

    failures = _sysctl_failures(name, facts, want)
    failures += _dropin_failures(name, facts, want)
    failures += _override_failures(name, facts, enabled)

    # management device: mgmt-br, or its VLAN device on a tagged management network
    ip4, errors = _read(facts, name, "ip4")
    failures += errors
    ip = management_ipv4(node)
    mgmt_dev = device_for_ipv4(ip4 or "", ip)
    if not mgmt_dev:
        return failures + [f"{name}: no interface holds the management address {ip}"]
    return failures + _device_failures(name, mgmt_dev, enabled)


def host_ipv6_state_failures():
    """Per node: config, sysctl runtime + drop-in, device address and NM profile agree."""
    failures = []
    for node in _nodes():
        failures += _check_node_state(node, _ipv6_enabled(node))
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
