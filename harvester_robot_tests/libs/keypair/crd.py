""" Keypair Component: CRD Implementation

Layer 4: Component and its implementation
"""
from kubernetes.client.rest import ApiException

from crd import create_cr, delete_cr, get_cr, wait_for_cr_condition, wait_for_cr_deleted
from constant import (
    DEFAULT_NAMESPACE, HARVESTER_API_GROUP, HARVESTER_API_VERSION,
    KEYPAIR_PLURAL, LABEL_TEST, LABEL_TEST_VALUE,
)
from utility.utility import logging
from .base import ApiBase


class CRD(ApiBase):
    """Keypair operations through the Kubernetes API"""

    def __init__(self):
        self.params = {
            "group": HARVESTER_API_GROUP,
            "version": HARVESTER_API_VERSION,
            "plural": KEYPAIR_PLURAL,
        }

    def create(self, name, public_key, namespace=DEFAULT_NAMESPACE):
        body = {
            "apiVersion": f"{HARVESTER_API_GROUP}/{HARVESTER_API_VERSION}",
            "kind": "KeyPair",
            "metadata": {"name": name, "namespace": namespace,
                         "labels": {LABEL_TEST: LABEL_TEST_VALUE}},
            "spec": {"publicKey": public_key},
        }
        logging(f"Creating KeyPair {namespace}/{name}")
        return create_cr(**self.params, namespace=namespace, body=body)

    def clone(self, source_name, name, namespace=DEFAULT_NAMESPACE):
        return self.create(name, self.get_public_key(source_name, namespace), namespace)

    def get_public_key(self, name, namespace=DEFAULT_NAMESPACE):
        return get_cr(**self.params, namespace=namespace, name=name)["spec"]["publicKey"]

    def wait_for_validated(self, name, namespace, timeout):
        return wait_for_cr_condition(**self.params, namespace=namespace, name=name,
                                     condition_type="validated", condition_status="True",
                                     timeout=timeout)

    def exists(self, name, namespace=DEFAULT_NAMESPACE):
        try:
            get_cr(**self.params, namespace=namespace, name=name)
            return True
        except ApiException as e:
            if e.status == 404:
                return False
            raise

    def delete(self, name, namespace=DEFAULT_NAMESPACE):
        logging(f"Deleting KeyPair {namespace}/{name}")
        delete_cr(**self.params, namespace=namespace, name=name)

    def wait_for_deleted(self, name, namespace, timeout):
        return wait_for_cr_deleted(**self.params, namespace=namespace, name=name,
                                   timeout=timeout)
