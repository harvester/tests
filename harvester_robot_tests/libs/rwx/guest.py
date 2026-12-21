"""Real NFS I/O in the guest; progress is acknowledged only after sync completes."""

import base64
import ipaddress
import json
import shlex
import uuid

import yaml

from image.image import Image
from vm.vm import VM
from utility.ssh import exec_command_in_vm, generate_ssh_keypair
from utility.utility import logging
from rwx.checks import HARVESTER, absent, get_resource, wait_for


WRITER = """#!/bin/bash
set -eu
cd "$1"
i=0
while true; do
    i=$((i + 1))
    printf '%s\\n' "$i" >> mnt/writer.log
    sync -f mnt/writer.log
    printf '%s\\n' "$i" > progress.tmp
    mv progress.tmp progress
    sleep 1
done
"""


class Guest:
    def __init__(self, name, config):
        self.name = name
        self.config = config
        self.vm = VM()
        self.image = Image()
        self.public_key, self.private_key = generate_ssh_keypair()
        self.directory = f"/root/{name}"
        self.mount = f"{self.directory}/mnt"
        self.image_created = False
        self.vm_created = False
        self.identity = None
        self.token = str(uuid.uuid4())

    def create(self, image_url):
        absent(lambda: get_resource(HARVESTER, "virtualmachineimages", self.name, "default"))
        self.image_created = True
        self.image.create_from_url(self.name, image_url)
        self.image.wait_for_downloaded(self.name, 600)
        # Match the second NIC by MAC, so image-dependent PCI/interface naming
        # does not accidentally put the static address on the pod interface.
        mac = "02:" + ":".join(f"{byte:02x}" for byte in uuid.uuid4().bytes[:5])
        pod_mac = "02:" + ":".join(f"{byte:02x}" for byte in uuid.uuid4().bytes[:5])
        network_data = yaml.safe_dump({
            "version": 2,
            "ethernets": {
                "pod": {"match": {"macaddress": pod_mac}, "dhcp4": True},
                "rwx": {"match": {"macaddress": mac}, "set-name": "rwx0",
                        "dhcp4": False, "dhcp6": False,
                        "addresses": [self.config.vm_address]},
            },
        })
        absent(lambda: get_resource("kubevirt.io", "virtualmachines", self.name, "default", "v1"))
        self.vm_created = True
        self.vm.create(
            self.name, self.name, 1, "2Gi", requests_memory="2Gi",
            ssh_public_key=self.public_key, network_data=network_data,
            pod_mac_address=pod_mac,
            extra_networks=[{"name": "rwx", "network_name": f"default/{self.name}",
                             "mac_address": mac}],
        )
        self.vm.wait_for_running(self.name, 600)
        wait_for("guest cloud-init", self.check_cloudinit)
        self.run("command -v mount.nfs4 >/dev/null || zypper --non-interactive install nfs-client",
                 timeout=300)
        self.run(f"ip -j address show dev rwx0 | grep -F "
                 f"{shlex.quote(self.config.vm_address.split('/')[0])}")

    def run(self, command, timeout=30):
        return exec_command_in_vm(
            self.name, "sudo bash -ec " + shlex.quote(command), "opensuse",
            pkey=self.private_key, timeout=30, use_port_forward=True,
            check=True, command_timeout=timeout,
        ).strip()

    def check_cloudinit(self):
        try:
            output = self.run("cloud-init status --format json")
        except TimeoutError as error:
            # A running VMI may still be booting. Retry this read-only probe
            # within the existing cloud-init deadline if SSH is not ready yet.
            raise AssertionError(f"Guest cloud-init check timed out: {error}") from error
        status = json.loads(output)
        assert status.get("status") == "done", f"cloud-init is not done: {status}"

    def mount_and_write(self, endpoint, volume):
        source = shlex.quote(f"{endpoint}:/{volume}")
        self.run(f"mkdir -p {self.mount}; "
                 f"mount -t nfs4 -o vers=4.1,hard,noresvport,timeo=50,retrans=2 "
                 f"{source} {self.mount}", timeout=120)
        # Assert the VIP route actually leaves via the static secondary NIC.
        route = json.loads(self.run(f"ip -j route get {shlex.quote(endpoint)}"))
        assert route[0]["dev"] == "rwx0", f"NFS route uses the wrong NIC: {route}"
        self.run(f"printf '%s' {shlex.quote(self.token)} > {self.mount}/sentinel; "
                 f"sync -f {self.mount}/sentinel")
        self.check_data()
        script = base64.b64encode(WRITER.encode()).decode()
        self.run(f"printf '%s' {shlex.quote(script)} | base64 -d > "
                 f"{self.directory}/writer.sh; "
                 f"nohup bash {self.directory}/writer.sh {self.directory} "
                 f"> {self.directory}/writer.log 2>&1 </dev/null & "
                 f"echo $! > {self.directory}/pid")
        wait_for("initial flushed writes", lambda: self.progress_after(1), 60)
        self.identity = self.read_identity()
        self.vmi_uid = get_resource(
            "kubevirt.io", "virtualmachineinstances", self.name, "default", "v1"
        )["metadata"]["uid"]

    def read_identity(self):
        return self.run(
            f"pid=$(cat {self.directory}/pid); kill -0 \"$pid\"; "
            "awk '{print $1, $22}' /proc/\"$pid\"/stat; "
            f"findmnt -rn -M {self.mount} -o ID,SOURCE,FSTYPE",
        )

    def progress(self):
        return int(self.run(f"cat {self.directory}/progress"))

    def progress_after(self, minimum):
        value = self.progress()
        assert value > minimum, f"Writer has not progressed beyond {minimum}: {value}"
        return value

    def check_data(self):
        data = self.run(f"cat {self.mount}/sentinel; sync -f {self.mount}/sentinel", timeout=30)
        assert data == self.token, "NFS data changed"

    def check_recovery(self, checkpoint):
        vmi = get_resource("kubevirt.io", "virtualmachineinstances", self.name, "default", "v1")
        assert vmi["metadata"]["uid"] == self.vmi_uid, "Guest VMI restarted"
        assert self.read_identity() == self.identity, "Writer restarted or NFS was remounted"
        self.progress_after(checkpoint)
        self.check_data()

    def diagnostics(self, targets):
        # Failed probes must not discard later evidence or wait on hard NFS I/O.
        commands = [
            "set +e",
            "echo '=== Addresses ==='; ip address",
            "echo '=== Routes and rules ==='; ip route show table all; ip rule",
            "echo '=== Neighbors before probes ==='; ip -s neigh show",
        ]
        for name, address in targets.items():
            address = shlex.quote(str(ipaddress.ip_address(address)))
            label = shlex.quote(f"=== {name}: {address}:2049 ===")
            commands.extend([
                f"echo {label}; ip route get {address}",
                "if timeout -k 1 5 bash -c 'exec 3<>\"/dev/tcp/$1/2049\"' "
                f"-- {address}; then echo 'TCP 2049: connected'; "
                "else echo \"TCP 2049: failed (exit $?)\"; fi",
            ])
        directory = shlex.quote(self.directory)
        commands.extend([
            "echo '=== Neighbors after probes ==='; ip -s neigh show",
            "echo '=== TCP connections ==='; ss -tnpo",
            "echo '=== Mounts ==='; cat /proc/mounts",
            "echo '=== Writer progress and log ==='",
            f"timeout -k 1 5 cat {directory}/progress {directory}/writer.log",
            "true",
        ])
        return self.run("\n".join(commands), timeout=30)

    def cleanup(self):
        errors = []
        if self.vm_created:
            try:
                self.run(f"test ! -f {self.directory}/pid || "
                         f"kill $(cat {self.directory}/pid); "
                         f"mountpoint -q {self.mount} && umount {self.mount} || true", timeout=15)
            except Exception as error:
                # Deleting the disposable VM is also the escape hatch for a hard
                # NFS mount blocked during a failed recovery.
                logging(f"Guest unmount failed; proceeding with VM deletion: {error}", "WARNING")
            try:
                self.vm.delete(self.name)
                self.vm.wait_for_deleted(self.name, 600)
            except Exception as error:
                errors.append(f"delete guest: {error}")
        if self.image_created:
            try:
                self.image.delete(self.name)
                self.image.wait_for_deleted(self.name, 600)
            except Exception as error:
                errors.append(f"delete image: {error}")
        if errors:
            raise AssertionError("\n".join(errors))
