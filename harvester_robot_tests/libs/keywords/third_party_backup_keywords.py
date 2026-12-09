"""Robot wrappers for third-party backup assertions; no API calls here."""

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../')))  # noqa E402
from backup.third_party import ThirdParty  # noqa E402


class third_party_backup_keywords:
    def __init__(self):
        self._checks = None

    @property
    def checks(self):
        if self._checks is None:
            self._checks = ThirdParty()
        return self._checks

    def check_lvm_storage(self, name):
        self.checks.check_storage(name)

    def check_job_credentials(self, name, kind, engine):
        self.checks.check_jobs(name, kind, engine)

    def check_backup_volumes(self, name, engine, storage_class):
        self.checks.check_backup(name, engine, storage_class)

    def check_restore_volumes(self, name, storage_class):
        self.checks.check_restore(name, storage_class)

    def get_parent_uid(self, name, kind):
        return self.checks.parent(name, kind)['metadata']['uid']

    def check_workload_cleanup(self, uid):
        self.checks.check_cleanup(uid)

    def check_restore_deleted(self, name):
        self.checks.check_absent(name, 'VirtualMachineRestore')
