"""Check engine dispatch, credential isolation, and storage handoff assertions."""

from copy import deepcopy
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from kubernetes import client
from kubernetes.client.rest import ApiException

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'libs'))
from backup.crd import CRD  # noqa E402
from backup.third_party import (  # noqa E402
    ThirdParty, PARENT_UID, PARENT_KIND, PARENT_NAME, PARENT_NAMESPACE,
)


class ThirdPartyTests(unittest.TestCase):
    def setUp(self):
        self.checks = ThirdParty()
        self.checks.core = Mock()
        self.checks.batch = Mock()
        self.parent = {'metadata': {'name': 'backup', 'namespace': 'default', 'uid': 'parent-uid'}}
        self.checks.parent = Mock(return_value=self.parent)
        for listing in (self.checks.batch.list_job_for_all_namespaces,
                        self.checks.core.list_pod_for_all_namespaces,
                        self.checks.core.list_persistent_volume_claim_for_all_namespaces,
                        self.checks.core.list_namespaced_secret):
            listing.return_value = SimpleNamespace(items=[])
        snapshots = patch('backup.third_party.list_cluster_cr', return_value={'items': []})
        snapshots.start()
        self.addCleanup(snapshots.stop)

    def fixtures(self, engine):
        keys = ['AWS_ACCESS_KEY_ID', 'AWS_SECRET_ACCESS_KEY', engine.upper() + '_PASSWORD']
        owner = {'apiVersion': 'batch/v1', 'kind': 'Job', 'name': 'job', 'uid': 'job-uid'}
        env = [{'name': key, 'valueFrom': {'secretKeyRef': {
            'name': 'job-credentials', 'key': key}}} for key in keys]
        pod = {'automountServiceAccountToken': False,
               'containers': [{'name': 'backup', 'env': env}]}
        job = {
            'metadata': {'name': 'job', 'uid': 'job-uid', 'namespace': 'harvester-system',
                         'labels': {PARENT_UID: 'parent-uid', PARENT_KIND: 'VirtualMachineBackup'},
                         'annotations': {PARENT_NAME: 'backup', PARENT_NAMESPACE: 'default'}},
            'spec': {'template': {'spec': pod}},
        }
        secret = {'metadata': {'name': 'job-credentials', 'ownerReferences': [owner]},
                  'immutable': True, 'data': {key: 'dGVzdA==' for key in keys}}
        api = client.ApiClient()
        return (api._ApiClient__deserialize(job, 'V1Job'),
                api._ApiClient__deserialize(secret, 'V1Secret'))

    def validate(self, job, secret, engine='restic'):
        self.checks.batch.list_job_for_all_namespaces.return_value = SimpleNamespace(items=[job])
        self.checks.core.read_namespaced_secret.return_value = secret
        self.checks.check_jobs('backup', 'VirtualMachineBackup', engine)

    def test_both_engines_use_job_owned_secrets(self):
        for engine in ('restic', 'kopia'):
            with self.subTest(engine=engine):
                self.validate(*self.fixtures(engine), engine)
                self.assertIn('job-uid', self.checks.job_uids)

    def test_credential_isolation_regressions_fail(self):
        job, secret = self.fixtures('restic')
        mutations = (
            lambda j, s: setattr(j.metadata, 'namespace', 'default'),
            lambda j, s: setattr(j.spec.template.spec, 'automount_service_account_token', True),
            lambda j, s: setattr(j.spec.template.spec.containers[0].env[0], 'value', 'plaintext'),
            lambda j, s: setattr(s.metadata.owner_references[0], 'uid', 'unrelated-job'),
            lambda j, s: s.data.update(KOPIA_PASSWORD='dGVzdA=='),
        )
        for mutate in mutations:
            changed_job, changed_secret = deepcopy(job), deepcopy(secret)
            mutate(changed_job, changed_secret)
            with self.assertRaises(AssertionError):
                self.validate(changed_job, changed_secret)

    def test_no_job_is_not_a_successful_observation(self):
        self.checks.batch.list_job_for_all_namespaces.return_value = SimpleNamespace(items=[])
        with self.assertRaisesRegex(AssertionError, 'Waiting to observe'):
            self.checks.check_jobs('backup', 'VirtualMachineBackup', 'restic')

    @patch('backup.crd.create_cr')
    def test_native_backup_default_and_selected_engines(self, create):
        backup = CRD()
        for engine in ('backup', 'restic', 'kopia'):
            if engine == 'backup':
                backup.create('vm', 'backup')
            else:
                backup.create('vm', 'backup', backup_type=engine)
            body = create.call_args.args[-1]
            self.assertEqual(body['spec']['type'], engine)
            self.assertEqual(body['metadata']['namespace'], 'default')

    def test_restore_deletion_does_not_hide_api_failures(self):
        self.checks.parent.side_effect = ApiException(status=404)
        self.checks.check_absent('restore', 'VirtualMachineRestore')
        self.checks.parent.side_effect = ApiException(status=403)
        with self.assertRaises(ApiException):
            self.checks.check_absent('restore', 'VirtualMachineRestore')

    def restore_fixture(self, namespace='default'):
        volume = {'volumeSize': 1024, 'progress': 100, 'persistentVolumeClaimSpec': {
            'metadata': {'name': 'destination', 'namespace': namespace}}}
        self.checks.parent.return_value = {
            'status': {'complete': True, 'progress': 100, 'restores': [volume]}}
        pvc = SimpleNamespace(
            metadata=SimpleNamespace(name='destination', namespace=namespace, uid='pvc-uid'),
            status=SimpleNamespace(phase='Bound'),
            spec=SimpleNamespace(volume_mode='Block', storage_class_name='lvm', volume_name='pv'))
        pv = SimpleNamespace(spec=SimpleNamespace(
            claim_ref=SimpleNamespace(name='destination', namespace=namespace, uid='pvc-uid'),
            persistent_volume_reclaim_policy='Delete'))
        self.checks.core.read_namespaced_persistent_volume_claim.return_value = pvc
        self.checks.core.read_persistent_volume.return_value = pv
        return pvc, pv

    def test_handoff_validates_exact_claim_and_reclaim_policy(self):
        _, pv = self.restore_fixture()
        self.checks.check_restore('restore', 'lvm')
        pv.spec.claim_ref.uid = 'staging-uid'
        with self.assertRaisesRegex(AssertionError, 'exact destination'):
            self.checks.check_restore('restore', 'lvm')
        pv.spec.claim_ref.uid = 'pvc-uid'
        pv.spec.persistent_volume_reclaim_policy = 'Retain'
        with self.assertRaisesRegex(AssertionError, 'original reclaim'):
            self.checks.check_restore('restore', 'lvm')

    def test_cleanup_keeps_verified_destination_claims(self):
        for namespace in ('default', 'harvester-system'):
            with self.subTest(namespace=namespace):
                pvc, _ = self.restore_fixture(namespace)
                self.checks.check_restore('restore', 'lvm')
                self.checks.core.list_persistent_volume_claim_for_all_namespaces.return_value = (
                    SimpleNamespace(items=[pvc]))
                self.checks.check_cleanup('parent-uid')

    def test_cleanup_rejects_staging_and_recreated_claims(self):
        destination, _ = self.restore_fixture()
        self.checks.check_restore('restore', 'lvm')
        for namespace, name in (('harvester-system', 'stage'), ('default', 'destination')):
            with self.subTest(namespace=namespace, name=name):
                leftover = deepcopy(destination)
                leftover.metadata = SimpleNamespace(namespace=namespace, name=name, uid='other')
                self.checks.core.list_persistent_volume_claim_for_all_namespaces.return_value = (
                    SimpleNamespace(items=[destination, leftover]))
                with self.assertRaisesRegex(AssertionError, f'PVC.*{namespace}/{name}'):
                    self.checks.check_cleanup('parent-uid')

    def test_failed_handoff_does_not_exempt_a_claim(self):
        pvc, pv = self.restore_fixture()
        pv.spec.claim_ref.uid = 'other'
        with self.assertRaises(AssertionError):
            self.checks.check_restore('restore', 'lvm')
        self.checks.core.list_persistent_volume_claim_for_all_namespaces.return_value = (
            SimpleNamespace(items=[pvc]))
        with self.assertRaisesRegex(AssertionError, 'PVC.*default/destination'):
            self.checks.check_cleanup('parent-uid')

    def test_cleanup_reports_remaining_jobs_and_pods(self):
        metadata = SimpleNamespace(namespace='harvester-system', name='transfer')
        resource = SimpleNamespace(metadata=metadata)
        for kind, listing in (('Job', self.checks.batch.list_job_for_all_namespaces),
                              ('Pod', self.checks.core.list_pod_for_all_namespaces)):
            with self.subTest(kind=kind):
                listing.return_value = SimpleNamespace(items=[resource])
                with self.assertRaisesRegex(AssertionError, f'{kind}.*harvester-system/transfer'):
                    self.checks.check_cleanup('parent-uid')
                listing.return_value = SimpleNamespace(items=[])

    @patch('backup.crd.delete_cr')
    def test_deletion_accepts_only_not_found(self, delete):
        backup = CRD()
        for method in (backup.delete, backup.delete_restore):
            with self.subTest(method=method.__name__):
                delete.side_effect = ApiException(status=404)
                method('missing')
                for status in (403, 409, 422, 500):
                    delete.side_effect = ApiException(status=status)
                    with self.assertRaises(ApiException) as raised:
                        method('existing')
                    self.assertEqual(raised.exception.status, status)


if __name__ == '__main__':
    unittest.main()
