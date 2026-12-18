"""Configure and clean up the cluster-wide backup target shared by Robot suites."""

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit
from uuid import uuid4

from constant import SETTING_BACKUP_TARGET
from setting import Setting
from utility.utility import logging


OWNER = 'tests.harvesterhci.io/backup-target-owner'


def _target_config(endpoint, bucket, region):
    url = urlsplit(endpoint)
    assert url.hostname and not (url.username or url.password or url.query or url.fragment), (
        "Backup endpoint must have a host and no credentials, query, or fragment"
    )
    if url.scheme == 'nfs':
        assert url.path, "NFS backup endpoint must include an export path"
        return {'type': 'nfs', 'endpoint': endpoint}
    assert url.scheme in ('http', 'https'), (
        "Backup endpoint must use nfs://, http://, or https://"
    )
    assert bucket and region, (
        "S3 requires BACKUP_TARGET_BUCKET_NAME and BACKUP_TARGET_BUCKET_REGION"
    )
    return {'type': 's3', 'endpoint': endpoint, 'bucketName': bucket,
            'bucketRegion': region, 'virtualHostedStyle': False}


def _matches(current, target):
    return all(current.get(key, False if key == 'virtualHostedStyle' else None) == value
               for key, value in target.items())


def _credentials():
    return {'accessKeyId': os.getenv('BACKUP_TARGET_ACCESS_KEY_ID', ''),
            'secretAccessKey': os.getenv('BACKUP_TARGET_SECRET_ACCESS_KEY', '')}


def _redact(message):
    for secret in _credentials().values():
        if secret:
            message = message.replace(secret, '***')
    return message


class BackupTarget:
    def __init__(self):
        self.setting = Setting()
        path = os.getenv('BACKUP_TARGET_STATE_FILE')
        self.state_file = Path(path) if path else None

    def _read(self):
        setting = self.setting.get(SETTING_BACKUP_TARGET)
        return setting, json.loads(setting.get('value') or '{}')

    def exists(self):
        _, target = self._read()
        return bool(target.get('type'))

    def configure(self, endpoint, bucket, region):
        target = _target_config(endpoint, bucket, region)
        setting, current = self._read()
        if _matches(current, target):
            return
        assert not current.get('type'), (
            "A different backup target is already configured; clear it before testing"
        )

        submitted = target.copy()
        if target['type'] == 's3':
            keys = _credentials()
            assert all(keys.values()), (
                "S3 requires BACKUP_TARGET_ACCESS_KEY_ID and BACKUP_TARGET_SECRET_ACCESS_KEY"
            )
            submitted.update(keys)

        metadata = {'resourceVersion': setting['metadata']['resourceVersion']}
        if self.state_file:
            # The PATCH can succeed even if the response is lost. Record the token
            # first and require the same token on the Setting before cleanup.
            owner = uuid4().hex
            self._save({'owner': owner, 'target': target})
            metadata['annotations'] = {OWNER: owner}
        self._update(json.dumps(submitted), metadata, 'configure')

    def _update(self, value, metadata, action):
        try:
            self.setting.update(SETTING_BACKUP_TARGET, value, metadata=metadata)
        except Exception as error:
            message = _redact(f'Failed to {action} backup target: {error}')
            raise AssertionError(message) from None

    def check_ready(self, endpoint='', bucket='', region=''):
        setting, target = self._read()
        if endpoint:
            expected = _target_config(endpoint, bucket, region)
            assert _matches(target, expected), "Backup target changed during setup"
        self._check_target(target)
        conditions = setting.get('status', {}).get('conditions', [])
        configured = next((c for c in conditions if c.get('type') == 'configured'), {})
        message = configured.get('message') or 'not configured'
        assert configured.get('status') == 'True', (
            _redact(f"Backup target is not ready: {message}")
        )
        self._record_generation(setting)

    @staticmethod
    def _check_target(target):
        target_type = target.get('type')
        assert target_type, "backup-target is not configured"
        assert target_type in ('s3', 'nfs'), f"Unsupported backup target type: {target_type}"
        if target_type == 'nfs':
            assert target.get('endpoint'), "NFS backup target has no endpoint"
            return
        assert target.get('bucketName'), "S3 backup target has no bucket name"
        assert target.get('bucketRegion'), "S3 backup target has no bucket region"
        assert not (target.get('accessKeyId') or target.get('secretAccessKey')), (
            "Waiting for Harvester to move S3 credentials into its Longhorn secret"
        )

    def _save(self, state):
        # Keep the original ownership record intact if a worker is interrupted.
        with TemporaryDirectory(dir=self.state_file.parent) as directory:
            pending = Path(directory) / 'state'
            pending.touch(mode=0o600)
            pending.write_text(json.dumps(state))
            pending.replace(self.state_file)

    def _load(self):
        if not self.state_file:
            return {}
        return json.loads(self.state_file.read_text() or '{}')

    def _record_generation(self, setting):
        # Masking S3 keys changes the Setting. Pin the first ready generation
        # so a later reconfiguration of the same bucket is preserved.
        state = self._load()
        if not state or 'generation' in state:
            return
        metadata = setting['metadata']
        if metadata.get('annotations', {}).get(OWNER) == state['owner']:
            state['generation'] = metadata['generation']
            self._save(state)

    def reset(self):
        state = self._load()
        if not state:
            return
        setting, target = self._read()
        metadata = setting['metadata']
        if not self._owns_target(state, metadata, target):
            logging('Backup target changed; leaving the current setting untouched')
            return
        patch = {'resourceVersion': metadata['resourceVersion'], 'annotations': {OWNER: None}}
        self._update('', patch, 'reset')

    @staticmethod
    def _owns_target(state, metadata, target):
        if metadata.get('annotations', {}).get(OWNER) != state['owner']:
            return False
        if 'generation' in state and metadata['generation'] != state['generation']:
            return False
        if not _matches(target, state['target']):
            return False
        # Harvester fills in zero-valued defaults when masking S3 keys.
        # A failed setup can still have the original keys in the Setting.
        expected = state['target'].copy()
        if expected['type'] == 's3':
            expected.update(_credentials())
        return all(not value or expected.get(key) == value for key, value in target.items())
