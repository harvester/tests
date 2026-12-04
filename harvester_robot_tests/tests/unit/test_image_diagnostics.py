"""Verify restore evidence is scoped, redacted, and never changes the test result."""

import base64
from copy import deepcopy
from io import StringIO
import json
import logging as std_logging
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

try:
    from kubernetes import client
    from kubernetes.client.rest import ApiException
    from robot.api import TestSuite as RobotSuite
except ModuleNotFoundError as error:
    raise unittest.SkipTest('Run these checks in harvester_robot_tests/venv') from error

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'libs'))
from image.crd import CRD  # noqa E402
from image.diagnostics import log_restore  # noqa E402
from utility.utility import logging  # noqa E402


class TestImageDiagnostics(unittest.TestCase):
    def setUp(self):
        self.image = {
            'metadata': {'name': 'restore-image', 'namespace': 'default', 'uid': 'image-uid',
                         'annotations': {'private': 'must-not-be-recorded'}},
            'spec': {'sourceType': 'restore',
                     'url': 's3://test@us-east-1/?backingImage=custom-bi'},
            'status': {'progress': 0, 'failed': 1},
        }
        self.api = patch('image.diagnostics.client.CustomObjectsApi').start().return_value
        self.core = patch('image.diagnostics.client.CoreV1Api').start().return_value
        self.log = patch('image.diagnostics.logging').start()
        self.addCleanup(patch.stopall)
        self.credentials = {'AWS_ACCESS_KEY_ID': 'test-access',
                            'AWS_SECRET_ACCESS_KEY': 'secret"with/slash',
                            'AWS_ENDPOINTS': 'http://minio:9000'}
        self.core.read_namespaced_secret.return_value = client.V1Secret(data={
            k: base64.b64encode(v.encode()).decode() for k, v in self.credentials.items()})
        self.api.get_namespaced_custom_object.side_effect = self.resource
        self.api.list_namespaced_custom_object.side_effect = self.resources
        self.core.list_namespaced_pod.side_effect = self.pods
        self.core.read_namespaced_pod_log.return_value = (
            'custom-bi restore failed AWS_ACCESS_KEY_ID=test-access '
            'AWS_SECRET_ACCESS_KEY=secret"with/slash\n'
            'other-bi unrelated operation')

    @staticmethod
    def resource(group, version, namespace, plural, name, **kwargs):
        return {'kind': plural, 'metadata': {'name': name},
                'status': {'message': 'cannot read custom-bi: test-access'}}

    @staticmethod
    def resources(group, version, namespace, plural, **kwargs):
        field = 'backingImage' if plural == 'backupbackingimages' else 'backingImages'
        values = ['custom-bi', 'other-bi']
        if field == 'backingImages':
            values = [{v: 'uuid'} for v in values]
        return {'items': [{'metadata': {'name': f'resource-{i}'}, 'spec': {field: v}}
                          for i, v in enumerate(values)]}

    @staticmethod
    def pods(namespace, label_selector, field_selector, **kwargs):
        pod = client.V1Pod(
            metadata=client.V1ObjectMeta(name=label_selector, uid='pod-uid'),
            spec=client.V1PodSpec(node_name='node-1', containers=[client.V1Container(
                name='restore', image='backing-image-manager:test',
                command=['must-not-be-recorded'], env=[client.V1EnvVar(
                    name='PRIVATE', value='must-not-be-recorded')])]),
            status=client.V1PodStatus(phase='Running', container_statuses=[
                client.V1ContainerStatus(name='restore', image='test', image_id='image-id',
                                         ready=False, restart_count=1)]))
        return client.V1PodList(items=[pod])

    def output(self):
        return '\n'.join(c.args[0] for c in self.log.call_args_list)

    def test_scoped_status_and_logs_are_redacted(self):
        self.image['status']['message'] = self.credentials['AWS_SECRET_ACCESS_KEY']
        log_restore(self.image)
        output = self.output()
        for key in ('AWS_ACCESS_KEY_ID', 'AWS_SECRET_ACCESS_KEY'):
            value = self.credentials[key]
            self.assertNotIn(value, output)
            self.assertNotIn(json.dumps(value)[1:-1], output)
        for value in ('VirtualMachineImage', 'backingimages/custom-bi',
                      'backingimagedatasources/custom-bi', 'BackupBackingImage',
                      'BackingImageManager', 'http://minio:9000',
                      'backing-image-manager:test', 'previous=True', 'restore failed'):
            self.assertIn(value, output)
        self.assertNotIn('must-not-be-recorded', output)
        self.assertNotIn('resource-1', output)
        self.assertEqual(self.core.list_namespaced_pod.call_args_list[1].kwargs['field_selector'],
                         'metadata.name=resource-0')
        for call in self.core.read_namespaced_pod_log.call_args_list:
            self.assertEqual(call.kwargs['limit_bytes'], 65536)
            self.assertEqual(call.kwargs['tail_lines'], 500)
            self.assertEqual(call.kwargs['_request_timeout'], 5)
        manager_logs = [c.args[0] for c in self.log.call_args_list
                        if '[app=longhorn-manager/restore' in c.args[0]]
        self.assertTrue(manager_logs)
        self.assertTrue(all('other-bi' not in value for value in manager_logs))

    def test_missing_resource_does_not_block_other_evidence(self):
        self.api.get_namespaced_custom_object.side_effect = ApiException(
            status=404, reason='must-not-be-recorded')
        log_restore(self.image)
        self.assertIn('status=404', self.output())
        self.assertIn('BackupBackingImage', self.output())
        self.assertIn('restore failed', self.output())
        self.assertNotIn('must-not-be-recorded', self.output())

    def test_cannot_redact_without_credentials(self):
        for error in (ApiException(status=403, reason='must-not-be-recorded'), None):
            with self.subTest(error=type(error).__name__):
                self.core.read_namespaced_secret.side_effect = error
                self.core.read_namespaced_secret.return_value = client.V1Secret(data={})
                log_restore(self.image)
                self.core.read_namespaced_pod_log.assert_not_called()
                self.assertNotIn('must-not-be-recorded', self.output())

    def test_non_restore_does_not_collect(self):
        self.image['spec']['sourceType'] = 'download'
        log_restore(self.image)
        self.core.read_namespaced_secret.assert_not_called()

    def test_wait_captures_first_failure_and_timeout(self):
        image = CRD()
        image.get = Mock(return_value=self.image)
        with patch('image.crd.time.time', side_effect=[0, 0, 0, 1, 1, 2]), \
                patch('image.crd.time.sleep'), patch('image.crd.log_restore') as capture:
            with self.assertRaisesRegex(AssertionError, 'did not download within 2s'):
                image.wait_for_downloaded('restore-image', timeout=2)
        self.assertEqual(capture.call_count, 2)
        self.assertEqual(image.get.call_count, 2)

    def test_wait_can_recover_after_failed_attempt(self):
        image = CRD()
        ready = deepcopy(self.image)
        ready['status'] = {'conditions': [{'type': 'Imported', 'status': 'True'}]}
        image.get = Mock(side_effect=[self.image, ready])
        with patch('image.crd.time.sleep'), patch('image.crd.log_restore') as capture:
            self.assertTrue(image.wait_for_downloaded('restore-image', timeout=2))
        capture.assert_called_once_with(self.image)

    def test_robot_artifact_contains_redacted_diagnostics(self):
        suite = RobotSuite('Image restore diagnostics')
        suite.resource.imports.library(str(ROOT / 'libs/keywords/image_keywords.py'))
        test = suite.tests.create('Restore times out')
        test.body.create_keyword('Wait For Image Downloaded', args=['restore-image', '1'])
        self.log.side_effect = logging
        with TemporaryDirectory() as directory, \
                patch.dict(os.environ, HARVESTER_OPERATION_STRATEGY='crd', RETRY_INTERVAL='0'), \
                patch.object(std_logging.getLogger(), 'handlers', []), \
                patch('image.crd.CRD.get', return_value=self.image):
            output = Path(directory) / 'output.xml'
            result = suite.run(output=str(output), log='NONE', report='NONE',
                               stdout=StringIO(), stderr=StringIO())
            self.assertEqual(result.return_code, 1)
            report = output.read_text()
        self.assertIn('did not download within 1s', report)
        self.assertIn('backingimagedatasources/custom-bi', report)
        self.assertIn('restore failed', report)
        self.assertNotIn('test-access', report)
        self.assertNotIn('secret&quot;with/slash', report)
        self.assertNotIn('secret"with/slash', report)
        self.assertNotIn('must-not-be-recorded', report)


if __name__ == '__main__':
    unittest.main()
