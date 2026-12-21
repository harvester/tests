"""Exercise backup target configuration through Robot without a Harvester cluster."""

from copy import deepcopy
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

# The repository's pytest-only environments do not install Robot dependencies.
try:
    from robot import run
    from robot.api import ExecutionResult
except ModuleNotFoundError as error:
    if error.name != 'robot':
        raise
    raise unittest.SkipTest('Run these checks in harvester_robot_tests/venv') from error

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'libs' / 'keywords'))
from backup_keywords import backup_keywords  # noqa E402


class TestBackupTarget(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.state = Path(self.directory.name) / 'state.json'
        self.state.touch(mode=0o600)
        self.credentials = {
            'BACKUP_TARGET_ACCESS_KEY_ID': 'test-access-key',
            'BACKUP_TARGET_SECRET_ACCESS_KEY': 'test-secret-key',
        }
        self.env = dict(self.credentials, BACKUP_TARGET_STATE_FILE=str(self.state),
                        BACKUP_TARGET_NFS_ENDPOINT='')
        self.endpoint = 'http://192.0.2.1:32768'
        self.target = {
            'type': 's3', 'endpoint': self.endpoint,
            'bucketName': 'harvester-e2e', 'bucketRegion': 'us-east-1',
            'virtualHostedStyle': False, 'accessKeyId': '', 'secretAccessKey': '',
        }
        self.resource = {
            'metadata': {'resourceVersion': '10', 'generation': 1},
            'value': '',
            'status': {'conditions': [{'type': 'configured', 'status': 'True'}]},
        }
        self.setting = Mock()
        self.setting.get.side_effect = lambda _: deepcopy(self.resource)
        self.setting.update.side_effect = self.update_target

        settings = patch('backup.target.Setting', return_value=self.setting)
        settings.start()
        self.addCleanup(settings.stop)

    def update_target(self, _, value, *, metadata):
        current = self.resource['metadata']
        self.assertEqual(metadata['resourceVersion'], current['resourceVersion'])
        current['resourceVersion'] = str(int(current['resourceVersion']) + 1)
        current['generation'] += 1
        current['annotations'] = metadata.get('annotations', {})
        if value:
            target = json.loads(value)
            if target['type'] == 's3':
                target['accessKeyId'] = target['secretAccessKey'] = ''
            value = json.dumps(target)
        self.resource['value'] = value
        return deepcopy(self.resource)

    def run_setup(self, endpoint='', bucket='harvester-e2e', region='us-east-1', timeout='0s',
                  nfs_endpoint=None):
        suite = Path(self.directory.name) / 'backup.robot'
        output = Path(self.directory.name) / 'output.xml'
        suite.write_text(
            '*** Settings ***\n'
            f'Resource    {ROOT / "keywords" / "backup.resource"}\n'
            '*** Test Cases ***\n'
            'Configure Shared Backup Target\n'
            '    Backup target is configured\n'
            '    Log Variables\n'
        )
        with patch.dict(os.environ, self.env):
            variables = [
                f'BACKUP_TARGET_ENDPOINT:{endpoint}', f'BACKUP_TARGET_BUCKET_NAME:{bucket}',
                f'BACKUP_TARGET_BUCKET_REGION:{region}', f'WAIT_TIMEOUT:{timeout}',
                'RETRY_INTERVAL:0.01s']
            if nfs_endpoint is not None:
                variables.append(f'BACKUP_TARGET_NFS_ENDPOINT:{nfs_endpoint}')
            run(str(suite), output=str(output), log='NONE', report='NONE', console='none',
                loglevel='TRACE', variable=variables)
        for secret in self.credentials.values():
            self.assertNotIn(secret, output.read_text())
            self.assertNotIn(secret, self.state.read_text())
        return ExecutionResult(str(output)).suite.tests[0]

    def cleanup_target(self):
        with patch.dict(os.environ, self.env):
            backup_keywords().reset_backup_target()

    def test_s3_setup_and_cleanup(self):
        result = self.run_setup(self.endpoint)
        self.assertEqual(result.status, 'PASS', result.message)
        supplied = json.loads(self.setting.update.call_args.args[1])
        expected = dict(self.target, accessKeyId=self.credentials['BACKUP_TARGET_ACCESS_KEY_ID'],
                        secretAccessKey=self.credentials['BACKUP_TARGET_SECRET_ACCESS_KEY'])
        self.assertEqual(supplied, expected)
        self.assertEqual(json.loads(self.resource['value']), self.target)
        self.cleanup_target()
        self.assertEqual(self.setting.update.call_args.args, ('backup-target', ''))
        self.assertEqual(self.resource['value'], '')

    def test_nfs_setup_and_cleanup(self):
        result = self.run_setup('nfs://server:/backup')
        self.assertEqual(result.status, 'PASS', result.message)
        self.setting.update.assert_called_once()
        self.assertEqual(json.loads(self.resource['value']),
                         {'type': 'nfs', 'endpoint': 'nfs://server:/backup'})
        self.cleanup_target()
        self.assertEqual(self.resource['value'], '')

    def test_legacy_nfs_override(self):
        legacy = 'nfs://legacy:/backup'
        for endpoint in ('', self.endpoint, 'nfs://generic:/backup'):
            with self.subTest(endpoint=endpoint):
                self.setting.update.reset_mock()
                result = self.run_setup(endpoint, bucket='', region='', nfs_endpoint=legacy)
                self.assertEqual(result.status, 'PASS', result.message)
                self.setting.update.assert_called_once()
                self.assertEqual(json.loads(self.resource['value']),
                                 {'type': 'nfs', 'endpoint': legacy})
                self.cleanup_target()
                self.assertEqual(self.resource['value'], '')

    def test_legacy_nfs_environment(self):
        legacy = 'nfs://environment:/backup'
        self.env['BACKUP_TARGET_NFS_ENDPOINT'] = legacy
        result = self.run_setup(self.endpoint)
        self.assertEqual(result.status, 'PASS', result.message)
        self.assertEqual(json.loads(self.resource['value']),
                         {'type': 'nfs', 'endpoint': legacy})

    def test_legacy_nfs_cli_precedence(self):
        self.env['BACKUP_TARGET_NFS_ENDPOINT'] = 'nfs://environment:/backup'
        result = self.run_setup(self.endpoint, nfs_endpoint='nfs://cli:/backup')
        self.assertEqual(result.status, 'PASS', result.message)
        self.assertEqual(json.loads(self.resource['value']),
                         {'type': 'nfs', 'endpoint': 'nfs://cli:/backup'})

    def test_empty_legacy_alias_uses_s3(self):
        self.env['BACKUP_TARGET_NFS_ENDPOINT'] = 'nfs://environment:/backup'
        result = self.run_setup(self.endpoint, nfs_endpoint='')
        self.assertEqual(result.status, 'PASS', result.message)
        self.assertEqual(json.loads(self.resource['value']), self.target)

    def test_existing_matching_target_is_preserved(self):
        self.resource['value'] = json.dumps(self.target)
        result = self.run_setup(self.endpoint)
        self.assertEqual(result.status, 'PASS', result.message)
        self.cleanup_target()
        self.setting.update.assert_not_called()
        self.assertEqual(self.state.read_text(), '')

    def test_conflicting_target_is_preserved(self):
        for changed in ({'type': 'nfs', 'endpoint': 'nfs://other:/backup'},
                        dict(self.target, bucketName='other'),
                        dict(self.target, bucketRegion='other'),
                        dict(self.target, virtualHostedStyle=True)):
            with self.subTest(target=changed):
                self.resource['value'] = json.dumps(changed)
                result = self.run_setup(self.endpoint)
                self.assertEqual(result.status, 'FAIL')
                self.assertIn('different backup target', result.message)
                self.setting.update.assert_not_called()

    def test_missing_s3_fields_fail(self):
        for overrides in ({'bucket': ''}, {'region': ''}):
            with self.subTest(overrides=overrides):
                result = self.run_setup(self.endpoint, **overrides)
                self.assertEqual(result.status, 'FAIL')
                self.assertIn('S3 requires', result.message)
        for field in self.credentials:
            with self.subTest(field=field):
                self.env[field] = ''
                result = self.run_setup(self.endpoint)
                self.assertEqual(result.status, 'FAIL')
                self.assertIn('S3 requires', result.message)
                self.env[field] = self.credentials[field]
        self.setting.update.assert_not_called()

    def test_unsupported_endpoint_fails(self):
        result = self.run_setup('ftp://server/path')
        self.assertEqual(result.status, 'FAIL')
        self.assertIn('must use nfs://', result.message)
        self.setting.update.assert_not_called()

    def test_unready_target_fails(self):
        self.resource['status']['conditions'][0].update(status='False', message='sync pending')
        result = self.run_setup(self.endpoint)
        self.assertEqual(result.status, 'FAIL')
        self.assertIn('sync pending', result.message)
        self.cleanup_target()
        self.assertEqual(self.resource['value'], '')

    def test_waits_for_secret_reconciliation(self):
        pending = deepcopy(self.resource)
        pending['value'] = json.dumps(dict(self.target, accessKeyId='pending'))
        ready = dict(self.resource, value=json.dumps(self.target))
        self.setting.get.side_effect = [deepcopy(self.resource), pending, ready]
        result = self.run_setup(self.endpoint, timeout='1s')
        self.assertEqual(result.status, 'PASS', result.message)
        self.setting.update.assert_called_once()

    def test_local_s3_target(self):
        self.target['endpoint'] = ''  # Native AWS S3 can use its default endpoint.
        self.resource['value'] = json.dumps(self.target)
        result = self.run_setup()
        self.assertEqual(result.status, 'PASS', result.message)
        self.setting.update.assert_not_called()

    def test_local_missing_target_skips(self):
        result = self.run_setup()
        self.assertEqual(result.status, 'SKIP')
        self.setting.update.assert_not_called()

    def test_api_error_hides_credentials(self):
        self.setting.update.side_effect = RuntimeError(str(self.credentials))
        result = self.run_setup(self.endpoint)
        self.assertEqual(result.status, 'FAIL')
        self.assertIn('Failed to configure backup target', result.message)

    def test_cleanup_preserves_a_replaced_target(self):
        result = self.run_setup(self.endpoint)
        self.assertEqual(result.status, 'PASS', result.message)
        self.resource['value'] = json.dumps({'type': 'nfs', 'endpoint': 'nfs://other:/backup'})
        self.setting.update.reset_mock()
        self.cleanup_target()
        self.setting.update.assert_not_called()

    def test_readiness_checks_the_whole_target(self):
        for change in ({'bucketName': 'other'}, {'bucketRegion': 'other'},
                       {'virtualHostedStyle': True}):
            with self.subTest(change=change):
                ready = dict(self.resource, value=json.dumps(dict(self.target, **change)))
                self.setting.get.side_effect = [dict(self.resource, value=''), ready]
                result = self.run_setup(self.endpoint)
                self.assertEqual(result.status, 'FAIL')
                self.assertIn('Backup target changed', result.message)

    def test_failed_setup_cannot_claim_another_runs_target(self):
        self.setting.update.side_effect = RuntimeError('conflict')
        self.assertEqual(self.run_setup(self.endpoint).status, 'FAIL')
        self.resource['value'] = json.dumps(self.target)
        self.setting.update.reset_mock()
        self.cleanup_target()
        self.setting.update.assert_not_called()

    def test_lost_response_still_cleans_up_our_target(self):
        def lose_response(*args, **kwargs):
            self.update_target(*args, **kwargs)
            raise RuntimeError('lost response')

        self.setting.update.side_effect = lose_response
        self.assertEqual(self.run_setup(self.endpoint).status, 'FAIL')
        self.setting.update.side_effect = self.update_target
        self.cleanup_target()
        self.assertEqual(self.resource['value'], '')

    def test_cleanup_preserves_edits_to_the_same_bucket(self):
        self.assertEqual(self.run_setup(self.endpoint).status, 'PASS')
        self.resource['value'] = json.dumps(dict(self.target, refreshIntervalInSeconds=600))
        self.setting.update.reset_mock()
        self.cleanup_target()
        self.setting.update.assert_not_called()

    def test_another_worker_cannot_claim_a_reconfigured_target(self):
        self.assertEqual(self.run_setup(self.endpoint).status, 'PASS')
        self.resource['metadata']['generation'] += 1
        self.setting.update.reset_mock()
        self.assertEqual(self.run_setup(self.endpoint).status, 'PASS')
        self.cleanup_target()
        self.setting.update.assert_not_called()

    def test_cleanup_allows_controller_metadata_updates(self):
        self.assertEqual(self.run_setup(self.endpoint).status, 'PASS')
        self.resource['metadata']['resourceVersion'] = '20'
        self.resource['value'] = json.dumps(dict(self.target, cert='', refreshIntervalInSeconds=0,
                                                 thirdPartyBackupEnabled=False))
        self.cleanup_target()
        self.assertEqual(self.resource['value'], '')

    def test_cleanup_failure_is_reported(self):
        result = self.run_setup(self.endpoint)
        self.assertEqual(result.status, 'PASS', result.message)
        self.setting.update.side_effect = RuntimeError('VM backup in progress')
        with self.assertRaisesRegex(AssertionError, 'Failed to reset.*VM backup in progress'):
            self.cleanup_target()


if __name__ == '__main__':
    unittest.main()
