"""Kubernetes assertions for Restic/Kopia workloads and LVM restore handoff."""

from kubernetes import client
from kubernetes.client.rest import ApiException

from crd import get_cr, list_cluster_cr
from constant import (
    DEFAULT_NAMESPACE, HARVESTER_NAMESPACE, HARVESTER_API_GROUP, HARVESTER_API_VERSION,
    VIRTUALMACHINEBACKUP_PLURAL, VIRTUALMACHINERESTORE_PLURAL, LVM_PROVISIONER,
)


PARENT_UID = 'harvesterhci.io/job-parent-uid'
PARENT_KIND = 'harvesterhci.io/job-parent-kind'
PARENT_NAME = 'harvesterhci.io/job-parent-name'
PARENT_NAMESPACE = 'harvesterhci.io/job-parent-namespace'
PASSWORD_KEYS = {'restic': 'RESTIC_PASSWORD', 'kopia': 'KOPIA_PASSWORD'}


class ThirdParty:
    def __init__(self):
        self.core = client.CoreV1Api()
        self.batch = client.BatchV1Api()
        self.storage = client.StorageV1Api()
        self.job_uids = set()
        self.destination_uids = set()

    def parent(self, name, kind):
        plurals = {'VirtualMachineBackup': VIRTUALMACHINEBACKUP_PLURAL,
                   'VirtualMachineRestore': VIRTUALMACHINERESTORE_PLURAL}
        return get_cr(HARVESTER_API_GROUP, HARVESTER_API_VERSION,
                      DEFAULT_NAMESPACE, plurals[kind], name)

    def check_storage(self, name):
        storage = self.storage.read_storage_class(name)
        assert storage.provisioner == LVM_PROVISIONER, 'This suite requires an LVM StorageClass'
        assert storage.reclaim_policy == 'Delete', 'This suite requires reclaimPolicy=Delete'

    def check_absent(self, name, kind):
        try:
            self.parent(name, kind)
        except ApiException as error:
            if error.status == 404:
                return
            raise
        raise AssertionError(f'{kind} {name} still exists')

    def check_jobs(self, name, kind, engine):
        parent = self.parent(name, kind)
        selector = f"{PARENT_UID}={parent['metadata']['uid']}"
        jobs = self.batch.list_job_for_all_namespaces(label_selector=selector).items
        assert jobs, f'Waiting to observe a {engine} Job for {name}'
        for job in jobs:
            self._check_job(job, parent, kind, engine)
            self.job_uids.add(job.metadata.uid)

    def _check_job(self, job, parent, kind, engine):
        meta = job.metadata
        assert meta.namespace == HARVESTER_NAMESPACE, 'Job must run in harvester-system'
        assert not meta.owner_references, 'Cross-namespace Job must use parent tracking'
        assert (meta.labels or {}).get(PARENT_KIND) == kind, 'Job parent kind mismatch'
        annotations = meta.annotations or {}
        assert annotations.get(PARENT_NAME) == parent['metadata']['name'], 'Job parent mismatch'
        assert annotations.get(PARENT_NAMESPACE) == DEFAULT_NAMESPACE, 'Parent namespace mismatch'
        pod = job.spec.template.spec
        assert pod.automount_service_account_token is False, 'Job must not mount an API token'
        keys = {'AWS_ACCESS_KEY_ID', 'AWS_SECRET_ACCESS_KEY', PASSWORD_KEYS[engine]}
        refs = {}
        for container in pod.containers:
            for env in container.env or []:
                if env.name in PASSWORD_KEYS.values():
                    assert env.name == PASSWORD_KEYS[engine], 'Job exposes another engine password'
                if env.name not in keys:
                    continue
                assert not env.value, 'Credential must not be embedded in the Job'
                ref = env.value_from.secret_key_ref if env.value_from else None
                assert ref and ref.key == env.name, 'Credential must use secretKeyRef'
                refs[env.name] = ref.name
        assert set(refs) == keys, 'Job must reference all three engine credentials'
        assert len(set(refs.values())) == 1, 'Job must use one credential Secret'
        secret = self.core.read_namespaced_secret(next(iter(refs.values())), meta.namespace)
        owners = secret.metadata.owner_references or []
        assert len(owners) == 1 and (owners[0].uid, owners[0].name, owners[0].kind) == (
            meta.uid, meta.name, 'Job'
        ), (
            'Credential Secret must belong to its Job'
        )
        assert secret.immutable is True, 'Per-Job credentials must be immutable'
        assert set(secret.data or {}) == keys, 'Secret must contain only the selected credentials'
        assert all(secret.data.values()), 'Job credentials must not be empty'

    def check_backup(self, name, engine, storage_class):
        backup = self.parent(name, 'VirtualMachineBackup')
        assert backup['spec']['type'] == engine, 'Unexpected backup engine'
        status = backup.get('status', {})
        assert status.get('readyToUse'), 'Backup is not ready'
        assert status.get('backupTarget', {}).get('repositoryID'), 'Repository identity is missing'
        volumes = status.get('volumeBackups', [])
        assert volumes, 'Backup has no volumes'
        for volume in volumes:
            spec = volume['persistentVolumeClaim']['spec']
            assert spec.get('volumeMode') == 'Block', 'Expected a Block volume backup'
            assert spec.get('storageClassName') == storage_class, 'Expected an LVM volume backup'

    def check_restore(self, name, storage_class):
        restore = self.parent(name, 'VirtualMachineRestore')
        status = restore.get('status', {})
        assert status.get('complete'), 'Restore is not complete'
        assert status.get('progress') == 100, 'Overall restore progress must reach 100'
        volumes = status.get('restores', [])
        assert volumes, 'Restore has no volumes'
        for volume in volumes:
            assert volume.get('volumeSize', 0) > 0, 'Restore volume size must be recorded'
            assert volume.get('progress') == 100, 'Volume restore progress must reach 100'
            claim = volume['persistentVolumeClaimSpec']['metadata']
            pvc = self.core.read_namespaced_persistent_volume_claim(
                claim['name'], claim.get('namespace', DEFAULT_NAMESPACE))
            assert pvc.status.phase == 'Bound', 'Destination PVC is not bound'
            assert pvc.spec.volume_mode == 'Block', 'Destination PVC must remain Block'
            assert pvc.spec.storage_class_name == storage_class, 'Destination must remain on LVM'
            pv = self.core.read_persistent_volume(pvc.spec.volume_name)
            ref = pv.spec.claim_ref
            assert (ref.namespace, ref.name, ref.uid) == (
                pvc.metadata.namespace, pvc.metadata.name, pvc.metadata.uid
            ), 'PV must be reserved for the exact destination PVC'
            assert pv.spec.persistent_volume_reclaim_policy == 'Delete', (
                'Handoff must restore the original reclaim policy'
            )
            self.destination_uids.add(pvc.metadata.uid)

    def check_cleanup(self, uid):
        assert uid, 'Cleanup checks require a parent UID'
        selector = f'{PARENT_UID}={uid}'
        for kind, listing in (('Job', self.batch.list_job_for_all_namespaces),
                              ('Pod', self.core.list_pod_for_all_namespaces)):
            self._check_removed(listing(label_selector=selector).items, kind)
        claims = self.core.list_persistent_volume_claim_for_all_namespaces(
            label_selector=selector).items
        # Destination claims keep parent tracking after handoff and belong to the VM.
        remaining = [pvc for pvc in claims if pvc.metadata.uid not in self.destination_uids]
        self._check_removed(remaining, 'PVC')
        for plural in ('volumesnapshots', 'volumesnapshotcontents'):
            snapshots = list_cluster_cr('snapshot.storage.k8s.io', 'v1', plural, selector)
            assert not snapshots.get('items'), 'Temporary snapshot resources remain'
        secrets = self.core.list_namespaced_secret(HARVESTER_NAMESPACE).items
        for secret in secrets:
            owners = secret.metadata.owner_references or []
            assert not any(owner.uid in self.job_uids for owner in owners), (
                'An observed Job credential Secret has not been garbage collected'
            )

    @staticmethod
    def _check_removed(resources, kind):
        names = [f'{item.metadata.namespace}/{item.metadata.name}' for item in resources]
        assert not names, f'Temporary {kind} resources remain: {", ".join(names)}'
