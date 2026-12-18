"""Run real pabot workers and runner cleanup against a local Setting API fixture."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import threading
import time
import unittest

try:
    import robot  # noqa F401
except ModuleNotFoundError as error:
    if error.name != 'robot':
        raise
    raise unittest.SkipTest('Run these checks in harvester_robot_tests/venv') from error

ROOT = Path(__file__).resolve().parents[2]


class SettingAPI(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def reply(self, body, status=200):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.reply(self.server.fixture.resource)

    def do_PATCH(self):
        fixture = self.server.fixture
        patch = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        metadata = fixture.resource['metadata']
        if patch['metadata']['resourceVersion'] != metadata['resourceVersion']:
            self.reply({'message': 'stale resource version', 'code': 409}, 409)
            return
        value = patch['value']
        fixture.updates.append(value)
        if not value and fixture.block_reset:
            self.reply({'message': 'VM backup in progress', 'code': 400}, 400)
            return
        # Hold the first worker in setup long enough to expose concurrent patches.
        time.sleep(0.15)
        if value:
            target = json.loads(value)
            if target['type'] == 's3':
                target['accessKeyId'] = target['secretAccessKey'] = ''
            value = json.dumps(target)
        annotations = patch['metadata']['annotations']
        metadata['annotations'] = {k: v for k, v in annotations.items() if v is not None}
        metadata['generation'] += 1
        metadata['resourceVersion'] = str(int(metadata['resourceVersion']) + 1)
        fixture.resource['value'] = value
        self.reply(fixture.resource)


class TestBackupRunner(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name)
        self.resource = {
            'metadata': {'resourceVersion': '10', 'generation': 1},
            'value': '',
            'status': {'conditions': [{'type': 'configured', 'status': 'True'}]},
        }
        self.updates = []
        self.block_reset = False
        api = ThreadingHTTPServer(('127.0.0.1', 0), SettingAPI)
        api.fixture = self
        threading.Thread(target=api.serve_forever, daemon=True).start()
        self.addCleanup(api.server_close)
        self.addCleanup(api.shutdown)
        self.server = f'http://127.0.0.1:{api.server_port}'
        self.write_config()
        (self.path / 'fixture.resource').write_text(
            '*** Settings ***\n'
            f'Resource    {ROOT / "keywords" / "backup.resource"}\n'
            '*** Keywords ***\n'
            'Initialize Fixture\n'
            '    common_keywords.init k8s api client\n'
            '    Backup target is configured\n'
        )
        self.env = {key: value for key, value in os.environ.items()
                    if not key.startswith(('BACKUP_TARGET_', 'KUBERNETES_'))}
        self.env.update(
            PATH=f'{Path(sys.executable).parent}:{os.environ["PATH"]}',
            KUBECONFIG=str(self.path / 'kubeconfig'),
            HARVESTER_ENDPOINT=self.server, HARVESTER_OPERATION_STRATEGY='crd',
            BACKUP_TARGET_ENDPOINT='http://192.0.2.1:9000',
            BACKUP_TARGET_BUCKET_NAME='harvester-e2e', BACKUP_TARGET_BUCKET_REGION='us-east-1',
            BACKUP_TARGET_ACCESS_KEY_ID='runner-access-key',
            BACKUP_TARGET_SECRET_ACCESS_KEY='runner-secret-key',
            NO_PROXY='127.0.0.1,localhost',
        )

    def write_config(self):
        config = {
            'apiVersion': 'v1', 'kind': 'Config',
            'clusters': [{'name': 'fixture', 'cluster': {'server': self.server}}],
            'users': [{'name': 'fixture', 'user': {}}],
            'contexts': [{'name': 'fixture',
                          'context': {'cluster': 'fixture', 'user': 'fixture'}}],
            'current-context': 'fixture',
        }
        (self.path / 'kubeconfig').write_text(json.dumps(config))

    def run_workers(self, failing=False, processes=2):
        suites = self.path / 'suites'
        suites.mkdir()
        endpoint = self.env.get('BACKUP_TARGET_NFS_ENDPOINT') or self.env['BACKUP_TARGET_ENDPOINT']
        for index in range(2):
            (suites / f'worker{index}.robot').write_text(
                '*** Settings ***\n'
                'Resource    ../fixture.resource\n'
                'Suite Setup    Initialize Fixture\n'
                '*** Test Cases ***\n'
                'Use Shared Target\n'
                f'    Sleep    {0.3 + index * 0.3}s\n'
                f'    Backup target should be ready    {endpoint}\n'
                + ('    Fail    Intentional test failure\n' if failing else '')
            )
        output = self.path / 'output'
        args = [str(ROOT / 'run.sh'), '-W', '-f', str(suites), '-d', str(output),
                '-v', 'WAIT_TIMEOUT:2s', '-v', 'RETRY_INTERVAL:0.05s']
        if processes:
            args += ['-p', str(processes)]
        result = subprocess.run(args, env=self.env, cwd=self.path, capture_output=True,
                                text=True, timeout=60)
        logs = result.stdout + result.stderr
        for path in output.rglob('*.xml'):
            logs += path.read_text()
        for key in ('BACKUP_TARGET_ACCESS_KEY_ID', 'BACKUP_TARGET_SECRET_ACCESS_KEY'):
            self.assertNotIn(self.env[key], logs)
        self.assertTrue((output / 'backup-cleanup' / 'output.xml').exists(), logs[-3000:])
        return result

    def test_parallel_setup_once_and_cleanup_after_all_workers(self):
        result = self.run_workers()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(len(self.updates), 2)  # One configuration, then one reset.
        self.assertEqual(self.updates[-1], '')
        self.assertEqual(self.resource['value'], '')
        self.assertEqual(self.resource['metadata']['annotations'], {})
        target = json.loads(self.updates[0])
        self.assertEqual(target['accessKeyId'], self.env['BACKUP_TARGET_ACCESS_KEY_ID'])
        self.assertEqual(target['secretAccessKey'], self.env['BACKUP_TARGET_SECRET_ACCESS_KEY'])

    def test_failure_still_cleans_up(self):
        result = self.run_workers(failing=True)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertEqual(self.resource['value'], '')
        self.assertEqual(len(self.updates), 2)

    def test_cleanup_failure_fails_run(self):
        self.block_reset = True
        result = self.run_workers()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn('VM backup in progress', result.stdout)
        self.assertEqual(len(self.updates), 2)

    def test_serial_nfs_setup_and_cleanup(self):
        self.env['BACKUP_TARGET_ENDPOINT'] = 'nfs://server:/backup'
        result = self.run_workers(processes=0)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(json.loads(self.updates[0]),
                         {'type': 'nfs', 'endpoint': 'nfs://server:/backup'})
        self.assertEqual(self.updates[1:], [''])

    def test_parallel_legacy_nfs_override(self):
        self.env['BACKUP_TARGET_NFS_ENDPOINT'] = 'nfs://legacy:/backup'
        result = self.run_workers()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(json.loads(self.updates[0]),
                         {'type': 'nfs', 'endpoint': 'nfs://legacy:/backup'})
        self.assertEqual(self.updates[1:], [''])


if __name__ == '__main__':
    unittest.main()
