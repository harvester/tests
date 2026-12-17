"""
Keypair (SSH Key) Keywords - creates Keypair() instance and delegates - NO direct API calls!
"""
import os
import sys

# Add the path to the utility module
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../'))) # noqa E402
from utility.utility import logging # noqa E402
from keypair import Keypair # noqa E402
from constant import DEFAULT_NAMESPACE, DEFAULT_TIMEOUT_SHORT # noqa E402


class keypair_keywords:
    """Layer 3: Keypair keyword wrapper - creates Keypair component and delegates"""

    def __init__(self):
        self.keypair = Keypair()

    # ---- user actions and checks (selected strategy) ----
    def create_keypair(self, name, public_key, namespace=DEFAULT_NAMESPACE):
        logging(f'Creating keypair {namespace}/{name}')
        return self.keypair.create(name, public_key, namespace)

    def clone_keypair(self, source_name, name, namespace=DEFAULT_NAMESPACE):
        logging(f'Cloning keypair {namespace}/{source_name} to {name}')
        return self.keypair.clone(source_name, name, namespace)

    def delete_keypair(self, name, namespace=DEFAULT_NAMESPACE):
        logging(f'Deleting keypair {namespace}/{name}')
        return self.keypair.delete(name, namespace)

    def get_keypair_public_key(self, name, namespace=DEFAULT_NAMESPACE):
        return self.keypair.get_public_key(name, namespace)

    def wait_for_keypair_validated(self, name, namespace=DEFAULT_NAMESPACE,
                                   timeout=DEFAULT_TIMEOUT_SHORT):
        logging(f'Waiting for keypair {namespace}/{name} to be validated')
        return self.keypair.wait_for_validated(name, namespace, int(timeout))

    def wait_for_keypair_deleted(self, name, namespace=DEFAULT_NAMESPACE,
                                 timeout=DEFAULT_TIMEOUT_SHORT):
        logging(f'Waiting for keypair {namespace}/{name} to be deleted')
        return self.keypair.wait_for_deleted(name, namespace, int(timeout))

    # ---- setup / cleanup (always API) ----
    def create_keypair_via_api(self, name, public_key, namespace=DEFAULT_NAMESPACE,
                               timeout=DEFAULT_TIMEOUT_SHORT):
        """Setup: create through the API and wait until validated"""
        logging(f'Creating keypair {namespace}/{name} via API')
        return self.keypair.create_via_api(name, public_key, namespace, int(timeout))

    def keypair_exists_via_api(self, name, namespace=DEFAULT_NAMESPACE):
        return self.keypair.exists_via_api(name, namespace)

    def delete_keypair_via_api(self, name, namespace=DEFAULT_NAMESPACE,
                               timeout=DEFAULT_TIMEOUT_SHORT):
        """Cleanup: delete through the API and wait until gone"""
        logging(f'Deleting keypair {namespace}/{name} via API')
        return self.keypair.delete_via_api(name, namespace, int(timeout))
