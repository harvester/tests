"""Exercise guest data commands and the backup suite with local disk fixtures."""

import hashlib
from io import BytesIO, StringIO
import os
from pathlib import Path
import shlex
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, call, patch

try:
    from robot.api import TestSuite as RobotSuite
except ModuleNotFoundError as error:
    if error.name != 'robot':
        raise
    raise unittest.SkipTest('Run these checks in harvester_robot_tests/venv') from error

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'libs' / 'keywords'))
from backup_keywords import backup_keywords  # noqa E402
from common_keywords import common_keywords  # noqa E402
from vm_keywords import vm_keywords  # noqa E402
from utility import ssh  # noqa E402
from vm import VM  # noqa E402
from vm.base import DATA_FILE  # noqa E402


class TestVMData(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name)
        for name in ('source', 'restored'):
            (self.path / name).mkdir()
        self.guest = patch('vm.base.exec_command_in_vm', side_effect=self.exec_guest).start()
        self.addCleanup(patch.stopall)

    def data_path(self, vm_name):
        return self.path / vm_name / 'data'

    def exec_guest(self, vm_name, command, username, pkey=None, check=False):
        command = command.replace(DATA_FILE,
                                  shlex.quote(str(self.data_path(vm_name))))
        result = subprocess.run(['sh', '-c', command], capture_output=True, text=True)
        if check and result.returncode:
            raise AssertionError(f'Guest command failed: {result.stderr}')
        return result.stdout + result.stderr

    def test_real_data_for_both_strategies(self):
        for strategy in ('crd', 'rest'):
            with self.subTest(strategy=strategy), \
                    patch.dict(os.environ, HARVESTER_OPERATION_STRATEGY=strategy):
                vm = VM()
                checksum = vm.write_data('source', 1, 'opensuse', pkey='guest-key')
                data = self.data_path('source').read_bytes()
                self.assertEqual(len(data), 1024 * 1024)
                self.assertEqual(checksum, hashlib.sha256(data).hexdigest())
                self.assertEqual(vm.get_data_checksum('source', 'opensuse'), checksum)
                self.data_path('source').write_bytes(b'changed after backup')
                self.assertNotEqual(vm.get_data_checksum('source', 'opensuse'), checksum)

    def test_missing_file_fails(self):
        with self.assertRaisesRegex(AssertionError, 'Guest command failed'):
            VM().get_data_checksum('source', 'opensuse')

    def test_failed_write_or_sync_cannot_return_old_checksum(self):
        vm = VM()
        vm.write_data('source', 1, 'opensuse')
        for program in ('dd', 'sync'):
            with self.subTest(program=program):
                executable = self.path / program
                executable.write_text('#!/bin/sh\nexit 1\n')
                executable.chmod(0o755)
                with patch.dict(os.environ, PATH=f'{self.path}:{os.environ["PATH"]}'):
                    with self.assertRaisesRegex(AssertionError, 'Guest command failed'):
                        vm.write_data('source', 1, 'opensuse')
                executable.unlink()

    def test_invalid_output_fails(self):
        for output in ('', 'checksum-source-1', 'a' * 8, 'permission denied'):
            with self.subTest(output=output):
                self.guest.side_effect = None
                self.guest.return_value = output
                with self.assertRaisesRegex(AssertionError, 'Invalid SHA-256'):
                    VM().get_data_checksum('source', 'opensuse')

    def test_path_is_quoted(self):
        target = str(self.path / "data's file; exit 1")
        vm = VM()
        checksum = vm.write_data('source', 1, 'opensuse', path=target)
        self.assertEqual(vm.get_data_checksum('source', 'opensuse', path=target), checksum)

    def test_skip_without_target_or_host_key(self):
        suite_path = ROOT / 'tests/regression/backup/test_vm_backup.robot'
        suite = RobotSuite.from_file_system(str(suite_path))
        suite.teardown.name = 'No Operation'
        with patch.dict(os.environ, SSH_PRIVATE_KEY='', BACKUP_TARGET_ENDPOINT='',
                        BACKUP_TARGET_NFS_ENDPOINT=''), \
                patch.object(common_keywords, 'init_k8s_api_client', autospec=True), \
                patch.object(common_keywords, 'init_harvester_api_client', autospec=True), \
                patch.object(backup_keywords, 'has_backup_target', return_value=False,
                             autospec=True):
            result = suite.run(output='NONE', log='NONE', report='NONE',
                               stdout=StringIO(), stderr=StringIO())
        self.assertEqual(result.suite.status, 'SKIP', result.suite.message)
        self.assertIn('No backup target configured', result.suite.message)

    def test_robot_keeps_private_keys_out_of_trace(self):
        host_key = StringIO()
        ssh.RSAKey.generate(2048).write_private_key(host_key)
        output = self.path / 'output.xml'
        suite = RobotSuite(name='SSH')
        suite.resource.imports.resource(str(ROOT / 'keywords/backup.resource'))
        test = suite.tests.create('Write data with the generated key')
        test.body.create_keyword('Host SSH key should be valid')
        test.body.create_keyword('Generate SSH Keypair', assign=['${pub}', '${pri}'])
        test.body.create_keyword('Set Suite Variable', args=['${SSH_PRI_KEY}', '${pri}'])
        test.body.create_keyword('VM data is written for backup', args=['source'])
        test.body.create_keyword('Log Variables')
        with patch.dict(os.environ, SSH_PRIVATE_KEY=host_key.getvalue()), \
                patch.object(VM, 'wait_for_running'), patch.object(VM, 'wait_for_ip_addresses'), \
                patch.object(vm_keywords, 'wait_for_vm_cloudinit_done', autospec=True):
            result = suite.run(variable=['DATA_SIZE_MB:1'], output=str(output), loglevel='TRACE',
                               log='NONE', report='NONE', stdout=StringIO(), stderr=StringIO())
        self.assertEqual(result.suite.status, 'PASS', result.suite.tests[0].message)
        self.assertNotIn('PRIVATE KEY-----', output.read_text())
        key = self.guest.call_args.kwargs['pkey']
        with patch.object(ssh, 'SSHClient') as client:
            ssh._connect_to_vm_via_jumphost(Mock(), '192.0.2.2', 'opensuse', key)
        self.assertIs(client.return_value.connect.call_args.kwargs['pkey'].key, key)

    def test_backup_suite_detects_bad_restores(self):
        for fault, expected in ((None, 0), ('new', 1), ('replace', 1)):
            with self.subTest(fault=fault):
                self.run_backup_suite(fault, expected)

    def run_backup_suite(self, fault, expected):
        backend = Mock()

        def backup(*_):
            backend.data = self.data_path('source').read_bytes()

        def restore_new(*_):
            data = b'corrupted' if fault == 'new' else backend.data
            self.data_path('restored').write_bytes(data)

        def restore_replace(*_):
            # A no-op restore must fail: the source file was changed after backup.
            self.assertNotEqual(self.data_path('source').read_bytes(), backend.data)
            if fault != 'replace':
                self.data_path('source').write_bytes(backend.data)

        backend.create.side_effect = backup
        backend.restore_to_new_vm.side_effect = restore_new
        backend.restore_replace_vm.side_effect = restore_replace
        backend.get_backup_volume_names.return_value = []
        suite_path = ROOT / 'tests/regression/backup/test_vm_backup.robot'
        suite = RobotSuite.from_file_system(str(suite_path))
        suite.setup.name = suite.teardown.name = 'No Operation'
        for test in suite.tests:
            test.teardown.name = 'No Operation'
        with patch.object(backup_keywords, 'backup', backend), \
                patch.object(VM, 'wait_for_running'), patch.object(VM, 'wait_for_ip_addresses'), \
                patch.object(VM, 'stop'), patch.object(VM, 'wait_for_stopped'), \
                patch.object(vm_keywords, 'wait_for_vm_cloudinit_done', autospec=True):
            result = suite.run(
                variable=['VM_NAME:source', 'RESTORED_VM_NAME:restored', 'DATA_SIZE_MB:1'],
                output='NONE', log='NONE', report='NONE', stdout=StringIO(), stderr=StringIO(),
            )
        self.assertEqual(result.statistics.total.total, 4)
        failures = [test.message for test in result.suite.tests if test.failed]
        self.assertEqual(len(failures), expected, failures)
        for message in failures:
            self.assertIn('differs from the backup', message)


class TestGuestCommand(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.host, self.guest = Mock(), Mock()
        self.output = Mock()
        self.output.read.return_value = ('a' * 64 + '  -\n').encode()
        self.output.channel.recv_exit_status.return_value = 0
        self.guest.exec_command.return_value = (None, self.output, BytesIO())
        self.ready = {'status': {
            'nodeName': 'node',
            'interfaces': [{'name': 'default', 'ipAddress': '192.0.2.2'}],
        }}
        api = patch.object(ssh.client, 'CustomObjectsApi').start().return_value
        self.get_vmi = api.get_namespaced_custom_object
        self.get_vmi.return_value = self.ready
        self.sleep = patch.object(ssh, 'sleep', side_effect=self.wait).start()
        patch.object(ssh, 'monotonic', side_effect=lambda: self.now).start()
        patch.object(ssh, '_get_node_internal_ip', return_value='192.0.2.1').start()
        self.open_host = patch.object(
            ssh, '_open_jumphost_connection', return_value=self.host).start()
        patch.object(ssh, '_enable_jumphost_forwarding', return_value=False).start()
        self.connect_guest = patch.object(
            ssh, '_connect_to_vm_via_jumphost', return_value=self.guest).start()
        self.addCleanup(patch.stopall)

    def wait(self, seconds):
        self.now += seconds

    def test_ready_vm_runs_command_once(self):
        output = ssh.exec_command_in_vm('source', 'sha256sum file', 'opensuse', check=True)
        self.assertEqual(output, 'a' * 64 + '  -\n')
        self.sleep.assert_not_called()
        self.guest.exec_command.assert_called_once_with('sha256sum file')
        self.guest.close.assert_called_once()
        self.host.close.assert_called_once()

    def test_waits_for_node_and_ip_before_running_command(self):
        self.get_vmi.side_effect = [
            {},
            {'status': None},
            {'status': {'nodeName': 'node', 'interfaces': None}},
            {'status': {'nodeName': 'node', 'interfaces': [
                {'name': 'other', 'ipAddress': '192.0.2.3'}]}},
            {'status': {'nodeName': 'node', 'interfaces': [{'name': 'default'}]}},
            {'status': {'interfaces': self.ready['status']['interfaces']}},
            self.ready,
        ]
        ssh.exec_command_in_vm('source', 'write-data', 'opensuse', timeout=20, check=True)
        self.assertEqual(self.now, 18)
        self.assertEqual(self.get_vmi.call_count, 7)
        self.guest.exec_command.assert_called_once_with('write-data')
        # Address discovery and SSH connection share the caller's wait budget.
        self.connect_guest.assert_called_once_with(self.host, '192.0.2.2', 'opensuse', None, 2)

    def test_missing_ip_times_out_without_running_command(self):
        self.get_vmi.return_value = {'status': {'nodeName': 'node', 'interfaces': []}}
        message = r'VM test/source.*network secondary.*within 5s.*node=node, ip=None'
        with self.assertRaisesRegex(AssertionError, message):
            ssh.exec_command_in_vm(
                'source', 'write-data', 'opensuse',
                namespace='test', network='secondary', timeout=5)
        self.assertEqual(self.sleep.call_args_list, [call(3), call(2)])
        self.assertEqual(self.get_vmi.call_args.kwargs['namespace'], 'test')
        self.open_host.assert_not_called()
        self.guest.exec_command.assert_not_called()

    def test_api_error_is_not_retried(self):
        error = ssh.client.exceptions.ApiException(status=403, reason='Forbidden')
        self.get_vmi.side_effect = error
        with self.assertRaises(ssh.client.exceptions.ApiException) as caught:
            ssh.exec_command_in_vm('source', 'write-data', 'opensuse')
        self.assertIs(caught.exception, error)
        self.get_vmi.assert_called_once()
        self.sleep.assert_not_called()
        self.open_host.assert_not_called()
        self.guest.exec_command.assert_not_called()

    def test_failed_exit_with_valid_checksum_is_rejected(self):
        self.output.channel.recv_exit_status.return_value = 1
        with self.assertRaisesRegex(AssertionError, r'failed \(exit 1\)'):
            ssh.exec_command_in_vm('source', 'sha256sum file', 'opensuse', check=True)
        self.guest.exec_command.assert_called_once_with('sha256sum file')
        self.sleep.assert_not_called()
        self.guest.close.assert_called_once()
        self.host.close.assert_called_once()
