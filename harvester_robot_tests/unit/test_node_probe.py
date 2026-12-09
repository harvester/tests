"""Check ownership and evidence retention when host diagnostic collection fails."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, create_autospec, patch

from kubernetes import client
from kubernetes.client.rest import ApiException

from rwx.node_probe import NodeProbe


def pod(name="probe", node="node1", phase="Running"):
    return client.V1Pod(
        metadata=client.V1ObjectMeta(name=name, uid="original"),
        spec=client.V1PodSpec(node_name=node, containers=[]),
        status=client.V1PodStatus(phase=phase, conditions=[
            client.V1PodCondition(type="Ready", status="True")]),
    )


class NodeProbeTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.output = Path(temporary.name)
        self.core = create_autospec(client.CoreV1Api, instance=True)
        self.save = Mock()
        self.probe = NodeProbe(self.core, self.output, self.save, "suite")
        waiter = patch("rwx.node_probe.wait_for", side_effect=lambda desc, check, limit: check())
        waiter.start()
        self.addCleanup(waiter.stop)

    def test_collects_other_nodes_after_one_create_fails(self):
        self.core.create_namespaced_pod.side_effect = [
            TimeoutError("create timeout"), pod(node="node2")]
        self.core.read_namespaced_pod.return_value = pod(node="node2")
        self.probe.start({"node1", "node2"}, ["192.168.100.16", "192.168.100.224"])
        self.assertEqual(len(self.probe.pods), 1)
        self.assertIn("create on node1", (self.output / "node-probe-errors.txt").read_text())
        requests = self.core.create_namespaced_pod.call_args_list
        for request in requests:
            manifest = request.args[1]
            self.assertNotIn("name", manifest["metadata"])
            self.assertEqual(manifest["metadata"]["labels"][self.probe.label], self.probe.owner)
        self.core.read_namespaced_pod.return_value = pod(phase="Succeeded")
        self.probe.finish()
        names = [call.args[0] for call in self.save.call_args_list]
        self.assertIn("node-node2", names)
        self.assertIn("node-node2-pod", names)

    def test_cleanup_finds_pod_after_lost_create_response(self):
        self.core.create_namespaced_pod.side_effect = TimeoutError("response lost")
        self.probe.start({"node1"}, ["192.168.100.224"])
        self.assertEqual(self.probe.pods, [])
        self.core.list_namespaced_pod.side_effect = [
            client.V1PodList(items=[pod()]), client.V1PodList(items=[])]
        self.probe.cleanup()
        request = self.core.delete_namespaced_pod.call_args
        self.assertEqual(request.args, ("probe", "longhorn-system"))
        self.assertEqual(request.kwargs["body"].preconditions.uid, "original")
        self.assertEqual(self.core.list_namespaced_pod.call_args.kwargs["label_selector"],
                         self.probe.selector)

    def test_cleanup_reports_delete_failures(self):
        self.probe.attempted = True
        self.core.list_namespaced_pod.return_value = client.V1PodList(
            items=[pod(), pod(name="second", node="node2")])
        self.core.delete_namespaced_pod.side_effect = [ApiException(status=403), None]
        with self.assertRaisesRegex(AssertionError, "Diagnostic pod deletion failed"):
            self.probe.cleanup()
        self.assertEqual(self.core.delete_namespaced_pod.call_count, 2)

    def test_finish_saves_logs_after_wait_failure(self):
        self.probe.pods = [pod()]
        self.core.read_namespaced_pod.side_effect = TimeoutError("node unreachable")
        self.probe.finish()
        errors = (self.output / "node-probe-errors.txt").read_text()
        self.assertIn("capture completion: node unreachable", errors)
        names = [call.args[0] for call in self.save.call_args_list]
        self.assertEqual(names, ["node-node1-stop", "node-node1", "node-node1-pod"])

    def test_rejects_invalid_capture_address_before_creating_pods(self):
        with self.assertRaises(ValueError):
            self.probe.start({"node1"}, ["192.168.100.1; other-command"])
        self.core.create_namespaced_pod.assert_not_called()
        self.probe.cleanup()
        self.core.list_namespaced_pod.assert_not_called()
