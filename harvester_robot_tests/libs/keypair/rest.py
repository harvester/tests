""" Keypair Component: REST Implementation

Layer 4: Component and its implementation
"""
import time
from datetime import datetime, timedelta

from constant import DEFAULT_NAMESPACE
from utility.utility import get_harvester_api_client, get_retry_count_and_interval, logging
from .base import ApiBase


class Rest(ApiBase):
    """Keypair operations through the Harvester REST API (api.keypairs)"""

    def __init__(self):
        self.retry_count, self.retry_interval = get_retry_count_and_interval()

    def _get(self, name, namespace):
        return get_harvester_api_client().keypairs.get(name, namespace)

    def create(self, name, public_key, namespace=DEFAULT_NAMESPACE):
        logging(f"Creating KeyPair {namespace}/{name}")
        code, data = get_harvester_api_client().keypairs.create(name, public_key, namespace)
        assert code == 201, f"Failed to create keypair {namespace}/{name}: {code}, {data}"
        return data

    def clone(self, source_name, name, namespace=DEFAULT_NAMESPACE):
        return self.create(name, self.get_public_key(source_name, namespace), namespace)

    def get_public_key(self, name, namespace=DEFAULT_NAMESPACE):
        code, data = self._get(name, namespace)
        assert code == 200, f"Failed to get keypair {namespace}/{name}: {code}, {data}"
        return data["spec"]["publicKey"]

    def wait_for_validated(self, name, namespace, timeout):
        endtime = datetime.now() + timedelta(seconds=timeout)
        while endtime > datetime.now():
            code, data = self._get(name, namespace)
            if code == 200:
                for cond in data.get("status", {}).get("conditions", []):
                    if cond.get("type") == "validated" and cond.get("status") == "True":
                        return True
            time.sleep(self.retry_interval)
        raise AssertionError(f"KeyPair {namespace}/{name} not validated within {timeout}s")

    def exists(self, name, namespace=DEFAULT_NAMESPACE):
        code, _ = self._get(name, namespace)
        return code == 200

    def delete(self, name, namespace=DEFAULT_NAMESPACE):
        logging(f"Deleting KeyPair {namespace}/{name}")
        code, data = get_harvester_api_client().keypairs.delete(name, namespace)
        assert code in (200, 204), f"Failed to delete keypair {namespace}/{name}: {code}, {data}"

    def wait_for_deleted(self, name, namespace, timeout):
        endtime = datetime.now() + timedelta(seconds=timeout)
        while endtime > datetime.now():
            if not self.exists(name, namespace):
                return True
            time.sleep(self.retry_interval)
        raise AssertionError(f"KeyPair {namespace}/{name} was not deleted within {timeout}s")
