""" Backup Keyword Wrapper

Layer 3: Keyword wrapper (NO direct API calls)
"""

import json
import os
import secrets
import sys
from pathlib import Path
from urllib.parse import urlsplit

# Add the path to the utility module
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../'))) # noqa E402
from backup import Backup  # noqa E402
from setting import Setting  # noqa E402
from constant import (  # noqa E402
    BACKUP_TYPE_BACKUP, SETTING_BACKUP_TARGET, DEFAULT_TIMEOUT_LONG, DEFAULT_TIMEOUT_SHORT,
)
from utility.utility import logging  # noqa E402


class backup_keywords:
    """Backup keyword wrapper - creates Backup component and delegates"""

    def __init__(self):
        """Initialize backup keywords with lazy loading"""
        self._backup = None
        self._setting = None

    @property
    def backup(self):
        """Lazy initialize backup to allow API client setup first"""
        if self._backup is None:
            self._backup = Backup()
        return self._backup

    @property
    def setting(self):
        """Lazy initialize setting to allow API client setup first"""
        if self._setting is None:
            self._setting = Setting()
        return self._setting

    def _get_target(self):
        value = self.setting.get(SETTING_BACKUP_TARGET).get('value')
        return json.loads(value or '{}')

    def has_backup_target(self):
        """Check whether a target exists without exposing its credentials to Robot."""
        return bool(self._get_target().get('type'))

    def _target_config(self, endpoint, bucket, region):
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

    def _matches(self, current, target):
        return all(current.get(key, False if key == 'virtualHostedStyle' else None) == value
                   for key, value in target.items())

    def _redact(self, message):
        for name in ('BACKUP_TARGET_ACCESS_KEY_ID', 'BACKUP_TARGET_SECRET_ACCESS_KEY',
                     'BACKUP_TARGET_REPOSITORY_PASSWORD'):
            secret = os.getenv(name)
            if secret:
                message = message.replace(secret, '***')
        return message

    def configure_backup_target(self, endpoint, bucket='', region='', third_party=False):
        """Configure NFS or S3; callers serialize this operation with a shared lock."""
        target = self._target_config(endpoint, bucket, region)
        if third_party:
            assert target['type'] == 's3', 'Third-party backups require an S3 target'
            target['thirdPartyBackupEnabled'] = True
        current = self._get_target()
        if self._matches(current, target):
            return
        assert not current.get('type'), (
            "A different backup target is already configured; clear it before testing"
        )
        public_target = target.copy()
        if target['type'] == 's3':
            # Read secrets here, not as Robot variables or keyword arguments.
            target['accessKeyId'] = os.getenv('BACKUP_TARGET_ACCESS_KEY_ID', '')
            target['secretAccessKey'] = os.getenv('BACKUP_TARGET_SECRET_ACCESS_KEY', '')
            assert target['accessKeyId'] and target['secretAccessKey'], (
                "S3 requires BACKUP_TARGET_ACCESS_KEY_ID and BACKUP_TARGET_SECRET_ACCESS_KEY"
            )
        if third_party:
            password = os.getenv('BACKUP_TARGET_REPOSITORY_PASSWORD', '')
            assert password.strip(), (
                'Set BACKUP_TARGET_REPOSITORY_PASSWORD for third-party backups'
            )
            target['thirdPartyRepositoryPassword'] = password
        self._save_target(public_target)
        try:
            self.setting.update(SETTING_BACKUP_TARGET, json.dumps(target))
        except Exception as error:
            raise AssertionError(self._redact(f'Failed to configure backup target: {error}')) \
                from None

    def reject_repository_password_change(self):
        """Exercise admission without exposing submitted credentials to Robot."""
        target = self._get_target()
        assert target.get('thirdPartyBackupEnabled'), 'Third-party backups must be enabled'
        for field, env in (('accessKeyId', 'BACKUP_TARGET_ACCESS_KEY_ID'),
                           ('secretAccessKey', 'BACKUP_TARGET_SECRET_ACCESS_KEY')):
            target[field] = os.getenv(env, '')
            assert target[field], f'Set {env} to test password admission'
        # A generated value avoids accidentally resubmitting the existing password.
        target['thirdPartyRepositoryPassword'] = secrets.token_hex(32)
        try:
            self.setting.update(SETTING_BACKUP_TARGET, json.dumps(target))
        except Exception as error:
            assert 'must match the password of the configured repository' in str(error), (
                'Password change failed for an unexpected reason'
            )
            return
        raise AssertionError('Admission accepted a different password for the same repository')

    def _save_target(self, target):
        """Record ownership before the request, including an interrupted update."""
        state_file = os.getenv('BACKUP_TARGET_STATE_FILE')
        if not state_file:
            return  # Direct robot/pabot runs leave the target available for reuse.
        with os.fdopen(os.open(state_file, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600),
                       'w') as state:
            json.dump(target, state)

    def reset_backup_target(self):
        """Called by run.sh after all workers exit; reset only a target we created."""
        state_file = os.getenv('BACKUP_TARGET_STATE_FILE')
        if not state_file or not Path(state_file).read_text():
            return
        target = json.loads(Path(state_file).read_text())
        if not self._matches(self._get_target(), target):
            logging('Backup target changed; leaving the current setting untouched')
            return
        try:
            self.setting.update(SETTING_BACKUP_TARGET, '')
        except Exception as error:
            raise AssertionError(self._redact(f'Failed to reset backup target: {error}')) \
                from None

    def check_backup_target(self, endpoint="", third_party=False):
        """Wait for the setting controller to configure the target and consume S3 keys."""
        setting = self.setting.get(SETTING_BACKUP_TARGET)
        target = json.loads(setting.get('value') or '{}')
        target_type = target.get('type')
        assert target_type, "backup-target is not configured"
        assert target_type in ('s3', 'nfs'), f"Unsupported backup target type: {target_type}"
        if endpoint:
            assert target.get('endpoint') == endpoint, (
                f"Expected backup target endpoint {endpoint}, got {target.get('endpoint', '')}"
            )
        if target_type == 's3':
            assert target.get('bucketName'), "S3 backup target has no bucket name"
            assert target.get('bucketRegion'), "S3 backup target has no bucket region"
            assert not (target.get('accessKeyId') or target.get('secretAccessKey')), (
                "Waiting for Harvester to move S3 credentials into its Longhorn secret"
            )
        else:
            assert target.get('endpoint'), "NFS backup target has no endpoint"

        if third_party:
            assert target_type == 's3' and target.get('thirdPartyBackupEnabled'), (
                'Enable third-party backups on the S3 target before running this suite'
            )
            assert not target.get('thirdPartyRepositoryPassword'), (
                'Waiting for Harvester to mask the repository password'
            )

        conditions = setting.get('status', {}).get('conditions', [])
        configured = next((c for c in conditions if c.get('type') == 'configured'), {})
        message = configured.get('message') or 'not configured'
        assert configured.get('status') == 'True', (
            self._redact(f"Backup target is not ready: {message}")
        )

    def get_backup_backing_image(self, backing_image_name):
        """{state, url, checksum} of the longhorn BackupBackingImage holding
        this backing image's copy on the backup target ({} when absent)"""
        return self.backup.get_backup_backing_image(backing_image_name)

    def create_backup(self, vm_name, backup_name, backup_type=BACKUP_TYPE_BACKUP):
        """Create a backup of the VM"""
        logging(f'Creating backup {backup_name} for VM {vm_name}')
        self.backup.create(vm_name, backup_name, backup_type=backup_type)

    def wait_for_backup_ready(self, backup_name, timeout=DEFAULT_TIMEOUT_LONG):
        """Wait for backup to become ready to use"""
        logging(f'Waiting for backup {backup_name} to be ready')
        self.backup.wait_for_ready(backup_name, int(timeout))

    def delete_backup(self, backup_name):
        """Delete a backup"""
        logging(f'Deleting backup {backup_name}')
        self.backup.delete(backup_name)

    def wait_for_backup_deleted(self, backup_name, timeout=DEFAULT_TIMEOUT_SHORT):
        """Wait for backup to be removed"""
        logging(f'Waiting for backup {backup_name} to be deleted')
        self.backup.wait_for_deleted(backup_name, int(timeout))

    def restore_backup_to_new_vm(self, backup_name, restore_name, new_vm_name):
        """Restore a backup into a brand-new VM"""
        logging(f'Restoring backup {backup_name} to new VM {new_vm_name}')
        self.backup.restore_to_new_vm(backup_name, restore_name, new_vm_name)

    def restore_backup_replace_vm(self, backup_name, restore_name, delete_volumes=True):
        """Restore a backup over its (stopped) source VM"""
        logging(f'Restoring backup {backup_name} replacing its source VM')
        self.backup.restore_replace_vm(backup_name, restore_name, delete_volumes)

    def wait_for_restore_completed(self, restore_name, timeout=DEFAULT_TIMEOUT_LONG):
        """Wait for a restore to complete"""
        logging(f'Waiting for restore {restore_name} to complete')
        self.backup.wait_for_restore_completed(restore_name, int(timeout))

    def delete_restore(self, restore_name):
        """Delete a restore bookkeeping object"""
        logging(f'Deleting restore {restore_name}')
        self.backup.delete_restore(restore_name)

    def get_backup_volume_names(self, backup_name):
        """Longhorn volume names recorded in the backup (capture before deleting it)"""
        return self.backup.get_backup_volume_names(backup_name)

    def cleanup_longhorn_backup_artifacts(self, volume_names, image_name):
        """Delete leftover longhorn BackupVolume/BackupBackingImage CRs for
        this suite's volumes and image"""
        logging(f'Cleaning longhorn backup artifacts (volumes={volume_names}, '
                f'image={image_name})')
        self.backup.cleanup_longhorn_backup_artifacts(volume_names, image_name)
