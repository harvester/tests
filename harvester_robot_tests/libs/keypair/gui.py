""" Keypair Component: GUI Implementation

Layer 4: Component and its implementation. Performs the user actions and
checks what the user sees in the Harvester dashboard (Advanced > SSH Keys)
with Playwright; migrated from the Cypress suite harvester-ui-tests
testcases/VM settings/ssh-keys.spec.ts. Test setup/cleanup use the API
(see keypair.py).
"""
from constant import DEFAULT_NAMESPACE
from gui.resource_page import ResourcePage
from gui.session import get_gui_session
from utility.utility import logging
from .base import Base

RESOURCE_TYPE = "harvesterhci.io.keypair"


class GUI(Base):
    """Keypair user actions and checks through the Harvester UI"""

    # The session is looked up per call: Robot instantiates keyword libraries
    # at import time, before Suite Setup has logged in.
    def _resource(self):
        return ResourcePage(get_gui_session(), RESOURCE_TYPE)

    def create(self, name, public_key, namespace=DEFAULT_NAMESPACE):
        logging(f"Creating SSH key {namespace}/{name} from UI")
        resource = self._resource()
        resource.goto_create()
        resource.fill_name_namespace_description(name, namespace)
        resource.textbox("SSH Key").fill(public_key)
        return resource.save()

    def clone(self, source_name, name, namespace=DEFAULT_NAMESPACE):
        logging(f"Cloning SSH key {namespace}/{source_name} to {name} from UI")
        resource = self._resource()
        resource.click_row_action(source_name, namespace, "Clone")
        # The clone form is pre-filled with the source key
        resource.expect(resource.textbox("SSH Key")).not_to_be_empty()
        resource.fill_name_namespace_description(name, namespace)
        return resource.save()

    def delete(self, name, namespace=DEFAULT_NAMESPACE):
        logging(f"Deleting SSH key {namespace}/{name} from UI")
        self._resource().delete(name, namespace)

    def get_public_key(self, name, namespace=DEFAULT_NAMESPACE):
        """Public key shown on the SSH key's detail (View Config) page"""
        resource = self._resource()
        resource.goto_detail(name, namespace)
        key = resource.textbox("SSH Key")
        resource.expect(key).not_to_be_empty()
        return key.input_value()

    def wait_for_validated(self, name, namespace, timeout):
        """The SSH Keys list shows the key as Validated"""
        self._resource().row_state_should_be(name, namespace, "Validated", timeout * 1000)
        return True

    def wait_for_deleted(self, name, namespace, timeout):
        """The key is no longer listed on the SSH Keys page"""
        self._resource().row_should_be_gone(name, namespace, timeout * 1000)
        return True
