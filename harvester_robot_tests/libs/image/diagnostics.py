"""Capture image restore failures in Robot's existing log artifact."""

import base64
import json
import os
from urllib.parse import parse_qs, quote, urlsplit

from kubernetes import client

from constant import (
    BACKINGIMAGE_PLURAL, BACKUPBACKINGIMAGE_PLURAL, IMAGE_SOURCE_RESTORE,
    LONGHORN_API_GROUP, LONGHORN_API_VERSION, LONGHORN_NAMESPACE,
)
from utility.utility import logging


def log_restore(image):
    """Best-effort diagnostics before controllers or suite cleanup remove evidence."""
    if image.get('spec', {}).get('sourceType') != IMAGE_SOURCE_RESTORE:
        return
    try:
        RestoreLog().collect(image)
    except Exception as error:
        # Diagnostic failures must not replace the original test result. API
        # exception bodies can contain credentials, so report only their type.
        logging(f'Image restore diagnostics unavailable: {type(error).__name__}', 'WARNING')


class RestoreLog:
    def __init__(self):
        self.api = client.CustomObjectsApi()
        self.core = client.CoreV1Api()
        self.secrets = []

    def collect(self, image):
        url = urlsplit(image['spec'].get('url', ''))
        if not self.load_credentials(url.scheme):
            return
        self.record('VirtualMachineImage', image)
        name = parse_qs(url.query).get('backingImage', [''])[0]
        if not name:
            return
        self.resource(BACKINGIMAGE_PLURAL, name)
        self.resource('backingimagedatasources', name)
        self.backups(name)
        self.pods(f'longhorn.io/backing-image-data-source={name}')
        self.managers(name)
        # Manager logs explain failures that prevent data-source Pod creation.
        self.pods('app=longhorn-manager', match=name)

    def load_credentials(self, scheme):
        # Data-source logs may repeat --credential arguments. Read their values
        # before collecting free-form messages, including preconfigured targets
        # whose credentials are not in the test runner's environment.
        secret = self.core.read_namespaced_secret(
            'harvester-backup-target-secret', LONGHORN_NAMESPACE, _request_timeout=5)
        data = secret.data or {}
        keys = ('AWS_ACCESS_KEY_ID', 'AWS_SECRET_ACCESS_KEY')
        if scheme == 's3' and not all(data.get(key) for key in keys):
            logging('Image restore diagnostics: S3 credentials unavailable; skipping logs',
                    'WARNING')
            return False
        self.secrets = [base64.b64decode(value).decode() for key, value in
                        data.items()
                        if value and key not in ('AWS_ENDPOINTS', 'VIRTUAL_HOSTED_STYLE')]
        self.secrets += [os.getenv(key, '') for key in (
            'BACKUP_TARGET_ACCESS_KEY_ID', 'BACKUP_TARGET_SECRET_ACCESS_KEY')]
        self.record('S3 endpoint', base64.b64decode(data.get('AWS_ENDPOINTS', '')).decode())
        return True

    def read(self, title, method, *args, **kwargs):
        try:
            return method(*args, _request_timeout=5, **kwargs)
        except Exception as error:
            logging(f'Image restore diagnostics: {title}: {type(error).__name__} '
                    f'(status={getattr(error, "status", "unknown")})', 'WARNING')
            return None

    def record(self, title, value):
        if value is None:
            return
        if isinstance(value, dict) and 'metadata' in value:
            # Exclude annotations, managedFields, and any last-applied manifest.
            metadata = value['metadata']
            value = dict(value, metadata={key: metadata[key] for key in
                         ('name', 'namespace', 'uid', 'ownerReferences', 'deletionTimestamp')
                         if key in metadata})
        text = value if isinstance(value, str) else json.dumps(value, indent=2, default=str)
        for secret in sorted(set(self.secrets), key=len, reverse=True):
            if secret:
                for encoded in (secret, json.dumps(secret)[1:-1], quote(secret, safe='')):
                    text = text.replace(encoded, '***')
        logging(f'Image restore diagnostics [{title}]\n{text}')

    def resource(self, plural, name):
        resource = self.read(f'{plural}/{name}', self.api.get_namespaced_custom_object,
                             LONGHORN_API_GROUP, LONGHORN_API_VERSION, LONGHORN_NAMESPACE,
                             plural, name)
        self.record(f'{plural}/{name}', resource)
        return resource

    def resources(self, plural):
        result = self.read(plural, self.api.list_namespaced_custom_object,
                           LONGHORN_API_GROUP, LONGHORN_API_VERSION, LONGHORN_NAMESPACE, plural)
        return (result or {}).get('items', [])

    def backups(self, name):
        for backup in self.resources(BACKUPBACKINGIMAGE_PLURAL):
            backing = backup.get('spec', {}).get('backingImage')
            backing = backing or backup.get('status', {}).get('backingImage')
            if backing == name:
                self.record('BackupBackingImage', backup)

    def managers(self, name):
        for manager in self.resources('backingimagemanagers'):
            if name not in manager.get('spec', {}).get('backingImages', {}):
                continue
            pod_name = manager['metadata']['name']
            self.record('BackingImageManager', manager)
            self.pods('longhorn.io/component=backing-image-manager',
                      field_selector=f'metadata.name={pod_name}', match=name)

    def pods(self, selector, field_selector='', match=''):
        result = self.read(selector, self.core.list_namespaced_pod, LONGHORN_NAMESPACE,
                           label_selector=selector, field_selector=field_selector)
        for pod in result.items if result else []:
            containers = (pod.spec.init_containers or []) + pod.spec.containers
            self.record(f'Pod/{pod.metadata.name}', {
                'name': pod.metadata.name, 'uid': pod.metadata.uid, 'node': pod.spec.node_name,
                'containers': [{'name': c.name, 'image': c.image} for c in containers],
                'status': pod.status.to_dict(),
            })
            # Never dump the Pod spec: its command/env may contain credentials.
            statuses = ((pod.status.init_container_statuses or []) +
                        (pod.status.container_statuses or []))
            restarted = {s.name for s in statuses if s.restart_count}
            for container in containers:
                self.logs(pod.metadata.name, container.name, False, match)
                if container.name in restarted:
                    self.logs(pod.metadata.name, container.name, True, match)

    def logs(self, pod, container, previous, match):
        title = f'{pod}/{container} previous={previous}'
        text = self.read(title, self.core.read_namespaced_pod_log, pod, LONGHORN_NAMESPACE,
                         container=container, previous=previous, timestamps=True,
                         tail_lines=500, limit_bytes=65536)
        if text is not None and match:
            text = '\n'.join(line for line in text.splitlines() if match in line)
        self.record(title, text)
