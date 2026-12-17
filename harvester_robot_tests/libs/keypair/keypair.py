""" Keypair Component - delegates to the CRD, REST or GUI implementation

Layer 4: Component and its implementation.

User actions (When) and checks (Then) go through HARVESTER_OPERATION_STRATEGY,
so under gui the test both acts and verifies in the browser. Test setup
(Given) and cleanup always use an API strategy - REST when selected, CRD
otherwise - to keep preconditions fast and independent of the UI.
"""
from constant import DEFAULT_NAMESPACE, HarvesterOperationStrategy
from keypair.crd import CRD
from keypair.gui import GUI
from keypair.rest import Rest
from utility.utility import get_operation_strategy


class Keypair:
    """Keypair (SSH Key) component"""

    def __init__(self):
        strategy = get_operation_strategy()
        self.api = Rest() if strategy == HarvesterOperationStrategy.REST else CRD()
        self.keypair = GUI() if strategy == HarvesterOperationStrategy.GUI else self.api

    # ---- user actions and checks (selected strategy) ----
    def create(self, name, public_key, namespace=DEFAULT_NAMESPACE):
        return self.keypair.create(name, public_key, namespace)

    def clone(self, source_name, name, namespace=DEFAULT_NAMESPACE):
        return self.keypair.clone(source_name, name, namespace)

    def delete(self, name, namespace=DEFAULT_NAMESPACE):
        return self.keypair.delete(name, namespace)

    def get_public_key(self, name, namespace=DEFAULT_NAMESPACE):
        return self.keypair.get_public_key(name, namespace)

    def wait_for_validated(self, name, namespace, timeout):
        return self.keypair.wait_for_validated(name, namespace, timeout)

    def wait_for_deleted(self, name, namespace, timeout):
        return self.keypair.wait_for_deleted(name, namespace, timeout)

    # ---- setup / cleanup (always API) ----
    def create_via_api(self, name, public_key, namespace, timeout):
        """Create and wait until validated"""
        self.api.create(name, public_key, namespace)
        return self.api.wait_for_validated(name, namespace, timeout)

    def exists_via_api(self, name, namespace=DEFAULT_NAMESPACE):
        return self.api.exists(name, namespace)

    def delete_via_api(self, name, namespace, timeout):
        """Delete and wait until gone"""
        self.api.delete(name, namespace)
        return self.api.wait_for_deleted(name, namespace, timeout)
