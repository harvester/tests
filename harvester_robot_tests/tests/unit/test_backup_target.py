"""Exercise backup target configuration through Robot without a Harvester cluster."""

from copy import deepcopy
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, PropertyMock, patch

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
            'value': '',
            'status': {'conditions': [{'type': 'configured', 'status': 'True'}]},
        }
        self.setting = Mock()
        self.setting.get.side_effect = lambda _: deepcopy(self.resource)
        self.setting.update.side_effect = self.update_target

    def update_target(self, _, value):
        if value:
            target = json.loads(value)
            if target['type'] == 's3':
                target['accessKeyId'] = target['secretAccessKey'] = ''
                if 'thirdPartyRepositoryPassword' in target:
                    target['thirdPartyRepositoryPassword'] = ''
            value = json.dumps(target)
        self.resource['value'] = value
        return deepcopy(self.resource)

    def run_setup(self, endpoint='', bucket='harvester-e2e', region='us-east-1', timeout='0s',
                  nfs_endpoint=None, third_party=False):
        suite = Path(self.directory.name) / 'backup.robot'
        output = Path(self.directory.name) / 'output.xml'
        suite.write_text(
            '*** Settings ***\n'
            f'Resource    {ROOT / "keywords" / "backup.resource"}\n'
            '*** Test Cases ***\n'
            'Configure Shared Backup Target\n'
            f'    Backup target is configured    third_party=${{{str(third_party).upper()}}}\n'
            '    Log Variables\n'
        )
        with patch.object(backup_keywords, 'setting', new_callable=PropertyMock) as mock, \
                patch.dict(os.environ, self.env):
            mock.return_value = self.setting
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
        wrapper = backup_keywords()
        wrapper._setting = self.setting
        with patch.dict(os.environ, self.env):
            wrapper.reset_backup_target()

    def test_minio_setup_and_cleanup(self):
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

    def test_third_party_password_is_private_and_masked(self):
        self.credentials['BACKUP_TARGET_REPOSITORY_PASSWORD'] = 'repository-test-password'
        self.env.update(self.credentials)
        result = self.run_setup(self.endpoint, third_party=True)
        self.assertEqual(result.status, 'PASS', result.message)
        supplied = json.loads(self.setting.update.call_args.args[1])
        self.assertTrue(supplied['thirdPartyBackupEnabled'])
        self.assertEqual(supplied['thirdPartyRepositoryPassword'], 'repository-test-password')
        self.assertEqual(json.loads(self.resource['value'])['thirdPartyRepositoryPassword'], '')
        self.assertNotIn('thirdPartyRepositoryPassword', json.loads(self.state.read_text()))
        self.cleanup_target()
        self.assertEqual(self.resource['value'], '')

    def test_third_party_requires_s3_and_password(self):
        for endpoint in (self.endpoint, 'nfs://server:/backup'):
            with self.subTest(endpoint=endpoint):
                result = self.run_setup(endpoint, third_party=True)
                self.assertEqual(result.status, 'FAIL')
                self.setting.update.assert_not_called()

    def test_does_not_enable_third_party_on_an_existing_target(self):
        self.resource['value'] = json.dumps(self.target)
        result = self.run_setup(self.endpoint, third_party=True)
        self.assertEqual(result.status, 'FAIL')
        self.setting.update.assert_not_called()

    def test_existing_enabled_target_is_reused(self):
        self.resource['value'] = json.dumps(dict(self.target, thirdPartyBackupEnabled=True))
        result = self.run_setup(self.endpoint, third_party=True)
        self.assertEqual(result.status, 'PASS', result.message)
        self.cleanup_target()
        self.setting.update.assert_not_called()

    def test_unmasked_repository_password_is_not_ready(self):
        self.resource['value'] = json.dumps(dict(
            self.target, thirdPartyBackupEnabled=True, thirdPartyRepositoryPassword='pending'))
        result = self.run_setup(self.endpoint, third_party=True)
        self.assertEqual(result.status, 'FAIL')
        self.assertIn('mask the repository password', result.message)

    def test_repository_password_is_redacted_from_errors(self):
        password = 'private-repository-password'
        self.credentials['BACKUP_TARGET_REPOSITORY_PASSWORD'] = password
        self.env.update(self.credentials)
        self.setting.update.side_effect = RuntimeError(password)
        result = self.run_setup(self.endpoint, third_party=True)
        self.assertEqual(result.status, 'FAIL')
        self.assertIn('Failed to configure', result.message)

    def test_nfs_setup_and_cleanup(self):
        result = self.run_setup('nfs://server:/backup')
        self.assertEqual(result.status, 'PASS', result.message)
        self.setting.update.assert_called_once_with(
            'backup-target', json.dumps({'type': 'nfs', 'endpoint': 'nfs://server:/backup'}))
        self.cleanup_target()
        self.assertEqual(self.resource['value'], '')

    def test_legacy_nfs_override(self):
        legacy = 'nfs://legacy:/backup'
        for endpoint in ('', self.endpoint, 'nfs://generic:/backup'):
            with self.subTest(endpoint=endpoint):
                self.setting.update.reset_mock()
                result = self.run_setup(endpoint, bucket='', region='', nfs_endpoint=legacy)
                self.assertEqual(result.status, 'PASS', result.message)
                self.setting.update.assert_called_once_with(
                    'backup-target', json.dumps({'type': 'nfs', 'endpoint': legacy}))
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

    def test_cleanup_failure_is_reported(self):
        result = self.run_setup(self.endpoint)
        self.assertEqual(result.status, 'PASS', result.message)
        self.setting.update.side_effect = RuntimeError('VM backup in progress')
        with self.assertRaisesRegex(AssertionError, 'Failed to reset.*VM backup in progress'):
            self.cleanup_target()


if __name__ == '__main__':
    unittest.main()
