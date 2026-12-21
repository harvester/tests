"""Bounded host network evidence around the RWX guest's connectivity probes."""

import ipaddress
import os
from pathlib import Path
import uuid

from kubernetes import client
from kubernetes.client.rest import ApiException

from rwx.checks import LH_SYSTEM, wait_for


class NodeProbe:
    def __init__(self, core, output, save_command, name):
        self.core, self.output, self.save_command = core, output, save_command
        self.name = name
        self.label = "harvesterhci.io/rwx-diagnostics"
        self.owner = str(uuid.uuid4())
        self.selector = f"{self.label}={self.owner}"
        self.pods = []
        self.attempted = False

    def start(self, nodes, addresses):
        addresses = sorted({str(ipaddress.ip_address(ip)) for ip in addresses})
        hosts = " or ".join(f"host {ip}" for ip in addresses)
        packet_filter = f"(arp or tcp port 2049) and ({hosts})"
        script = Path(__file__).with_name("node_probe.sh").read_text()
        for node in sorted(nodes):
            try:
                self.attempted = True
                pod = self.core.create_namespaced_pod(
                    LH_SYSTEM, self.manifest(node, script, packet_filter), _request_timeout=10)
                self.pods.append(pod)
            except Exception as error:
                self.record_error(f"create on {node}", error)
        if not self.pods:
            return
        try:
            wait_for("node packet captures", self.check_ready, 90)
        except Exception as error:
            self.record_error("capture readiness", error)

    def manifest(self, node, script, packet_filter):
        # Pod.create deletes existing names. Diagnostic pods must never do that.
        return {
            "apiVersion": "v1", "kind": "Pod",
            "metadata": {"generateName": f"{self.name}-probe-",
                         "labels": {self.label: self.owner}},
            "spec": {
                "nodeName": node, "hostNetwork": True, "hostPID": True,
                "automountServiceAccountToken": False, "restartPolicy": "Never",
                "activeDeadlineSeconds": 240, "terminationGracePeriodSeconds": 2,
                "tolerations": [{"operator": "Exists"}],
                "containers": [{
                    "name": "probe", "image": os.getenv("RWX_HOLDER_IMAGE", "busybox:1.37.0"),
                    "command": ["sh", "-c", script, "rwx-node-probe", packet_filter],
                    "securityContext": {"privileged": True, "runAsUser": 0},
                    "resources": {"requests": {"cpu": "10m", "memory": "32Mi"},
                                  "limits": {"memory": "128Mi"}},
                    "volumeMounts": [{"name": "host", "mountPath": "/host", "readOnly": True}],
                    "readinessProbe": {
                        "exec": {"command": ["test", "-f", "/run/rwx-probe/ready"]},
                        "periodSeconds": 1,
                    },
                }],
                "volumes": [{"name": "host", "hostPath": {"path": "/", "type": "Directory"}}],
            },
        }

    def check_ready(self):
        for pod in self.pods:
            current = self.core.read_namespaced_pod(
                pod.metadata.name, LH_SYSTEM, _request_timeout=5)
            assert any(c.type == "Ready" and c.status == "True"
                       for c in current.status.conditions or []), (
                f"Capture on {pod.spec.node_name} is not ready: {current.status.phase}")

    def finish(self):
        for pod in self.pods:
            name, node = pod.metadata.name, pod.spec.node_name
            self.save_command(f"node-{node}-stop", [
                "kubectl", "--request-timeout=10s", "exec", "--pod-running-timeout=5s",
                "-n", LH_SYSTEM, name,
                "--", "touch", "/run/rwx-probe/stop",
            ])
        try:
            wait_for("node diagnostics completion", self.check_finished, 75)
        except Exception as error:
            self.record_error("capture completion", error)
        for pod in self.pods:
            name, node = pod.metadata.name, pod.spec.node_name
            self.save_command(f"node-{node}", [
                "kubectl", "--request-timeout=20s", "logs", "-n", LH_SYSTEM, name,
                "--timestamps=true", "--limit-bytes=4194304",
            ])
            self.save_command(f"node-{node}-pod", [
                "kubectl", "--request-timeout=20s", "get", "pod", "-n", LH_SYSTEM,
                name, "-o", "yaml",
            ])

    def check_finished(self):
        for pod in self.pods:
            current = self.core.read_namespaced_pod(
                pod.metadata.name, LH_SYSTEM, _request_timeout=5)
            assert current.status.phase in ("Succeeded", "Failed"), (
                f"Node diagnostics on {pod.spec.node_name}: {current.status.phase}")

    def owned_pods(self):
        return self.core.list_namespaced_pod(
            LH_SYSTEM, label_selector=self.selector, _request_timeout=10).items

    def cleanup(self):
        if not self.attempted:
            return
        # Discover by ownership even when a successful create lost its API response.
        errors = []
        for pod in self.owned_pods():
            try:
                self.core.delete_namespaced_pod(
                    pod.metadata.name, LH_SYSTEM, _request_timeout=10,
                    body=client.V1DeleteOptions(
                        grace_period_seconds=0,
                        preconditions=client.V1Preconditions(uid=pod.metadata.uid)))
            except ApiException as error:
                if error.status != 404:
                    errors.append(f"{pod.metadata.name}: {error}")
            except Exception as error:
                errors.append(f"{pod.metadata.name}: {error}")
        if errors:
            raise AssertionError("Diagnostic pod deletion failed:\n" + "\n".join(errors))
        wait_for("diagnostic pod deletion", self.check_deleted, 30)

    def check_deleted(self):
        assert not self.owned_pods(), "Suite diagnostic pods still exist"

    def record_error(self, action, error):
        with (self.output / "node-probe-errors.txt").open("a") as stream:
            stream.write(f"{action}: {error}\n")
