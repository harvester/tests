""" Host Component: GUI Implementation of HostSettings

Layer 4. Edits a host's Custom Name / Console URL in the Harvester UI
(Hosts > Edit Config, or Edit YAML) and checks what the user sees.
Migrated from harvester-ui-tests testcases/dashboard/hosts.spec.ts.
"""
import time

from constant import HOST_CUSTOM_NAME_ANNOTATION, LONGHORN_PROVISIONER_LABELS
from gui.components.labeled_select import LabeledSelect
from gui.resource_page import ResourcePage
from gui.session import get_gui_session
from utility.utility import logging
from host.base import HostDisks, HostSettings

RESOURCE_TYPE = "harvesterhci.io.host"
API_TYPE = "node"
# A host's disks are saved to its blockdevices
BLOCKDEVICE_API_PATH = "/v1/harvester/harvesterhci.io.blockdevices"
# Longhorn rejects the host update while it syncs a disk change and the UI
# asks to "retry later"; the test retries Save like a user would
LONGHORN_DISK_SYNC_ERROR = "please retry later"
# Saving a disk change can take a while; bound the wait including retries
DISK_SAVE_TIMEOUT_S = 180


class GUI(HostSettings, HostDisks):
    """Host settings and disks through the Harvester UI"""

    # The session is looked up per call: Robot instantiates keyword libraries
    # at import time, before Suite Setup has logged in.
    def _resource(self):
        return ResourcePage(get_gui_session(), RESOURCE_TYPE, api_type=API_TYPE)

    def set_custom_name_and_console_url(self, node_name, custom_name, console_url):
        logging(f"Setting custom name/console URL of host {node_name} from UI")
        resource = self._resource()
        resource.goto_edit(node_name)
        resource.textbox("Custom Name").fill(custom_name)
        resource.textbox("Console URL").fill(console_url)
        resource.save(button="Save", expected_status=200)

    def set_custom_name_in_yaml(self, node_name, custom_name):
        """UI-only: add the custom-name annotation in the Edit YAML editor"""
        logging(f"Setting custom name of host {node_name} in the YAML editor")
        resource = self._resource()
        resource.goto_list()
        editor = resource.edit_yaml(node_name)
        editor.add_mapping_entry("annotations", f"{HOST_CUSTOM_NAME_ANNOTATION}: {custom_name}")
        resource.save(button="Save", expected_status=200)

    def wait_for_custom_name(self, node_name, custom_name, timeout):
        """The Hosts list shows the host under its custom name"""
        resource = self._resource()
        resource.goto_list()
        row = resource.table.row(node_name)
        resource.expect(row.get_by_role("link", name=custom_name, exact=True)).to_be_visible(
            timeout=timeout * 1000)
        return True

    def get_console_url(self, node_name):
        """Console URL shown in the host's Edit Config form"""
        resource = self._resource()
        resource.goto_edit(node_name)
        return resource.textbox("Console URL").input_value()

    # ---- HostDisks (Edit Config > Storage) ----
    def _storage_tab(self, resource):
        resource.page.get_by_role("tab", name="Storage", exact=True).click()
        panel = resource.page.get_by_role("tabpanel", name="Storage")
        resource.expect(panel).to_be_visible()
        return panel

    @staticmethod
    def _disks(panel):
        return panel.get_by_role("group", name="Array list input").get_by_role("group")

    def _edit_disk_row(self, resource, panel, dev_path):
        """Disk row in the edit form: its disabled Name textbox holds the device path"""
        name = resource.page.get_by_role("textbox", name="Name").and_(
            resource.page.locator(f'[value="{dev_path}"]'))
        return self._disks(panel).filter(has=name)

    def _save_disks(self, resource, provisioned):
        body = resource.save(button="Save", expected_status=200,
                             api_path=BLOCKDEVICE_API_PATH, wait_for_list=False)
        assert bool(body.get("spec", {}).get("provision")) == provisioned, \
            f"Blockdevice saved with provision={body.get('spec', {}).get('provision')}"
        # Wait for the list page while the form is still saving; save again
        # only when the UI shows Longhorn's "retry later" error.
        sync_error = resource.page.get_by_text(LONGHORN_DISK_SYNC_ERROR)
        save_button = resource.page.get_by_role("button", name="Save", exact=True)
        deadline = time.time() + DISK_SAVE_TIMEOUT_S
        while True:
            try:
                resource.expect_list_page(timeout_ms=5000)
                return
            except AssertionError:
                if time.time() >= deadline:
                    raise
                if sync_error.is_visible() and save_button.is_enabled():
                    logging("Longhorn is still syncing the host's disks, saving again",
                            level="WARNING")
                    save_button.click()

    def add_disk(self, node_name, dev_path, engine):
        logging(f"Adding disk {dev_path} ({engine}) to host {node_name} from UI")
        resource = self._resource()
        resource.goto_edit(node_name)
        panel = self._storage_tab(resource)
        panel.get_by_role("button", name="Add Disk", exact=True).click()
        resource.page.get_by_role("listbox").get_by_role("option", name=dev_path).click()
        row = self._edit_disk_row(resource, panel, dev_path)
        resource.expect(row).to_have_count(1)
        LabeledSelect(resource.page, scope=row).select(LONGHORN_PROVISIONER_LABELS[engine])
        self._save_disks(resource, provisioned=True)

    def remove_disk(self, node_name, dev_path):
        logging(f"Removing disk {dev_path} from host {node_name} from UI")
        resource = self._resource()
        resource.goto_edit(node_name)
        panel = self._storage_tab(resource)
        row = self._edit_disk_row(resource, panel, dev_path)
        resource.expect(row).to_have_count(1)
        # The row's remove button is its only button and has no accessible name
        # (harvester-ui-extension: worth an aria-label / data-testid)
        row.get_by_role("button").click()
        resource.expect(row).to_have_count(0)
        self._save_disks(resource, provisioned=False)

    def _detail_disk_row(self, resource, node_name, dev_path):
        resource.goto_detail(node_name)
        panel = self._storage_tab(resource)
        return self._disks(panel).filter(has_text=f"Name {dev_path} ")

    def wait_for_disk_provisioned(self, node_name, dev_path, engine, timeout):
        """The host's Storage tab lists the disk as Provisioned with `engine`.
        The tab shows disk conditions only on load, so it is reopened until
        Longhorn has added the disk."""
        resource = self._resource()

        def attempt(timeout_ms):
            row = self._detail_disk_row(resource, node_name, dev_path)
            resource.expect(row).to_contain_text("Provisioned", timeout=timeout_ms)
            resource.expect(row).to_contain_text(LONGHORN_PROVISIONER_LABELS[engine])
        resource.retry_with_reload(attempt, timeout)
        return True

    def wait_for_disk_removed(self, node_name, dev_path, timeout):
        """The host's Storage tab no longer lists the disk (reopened until it is gone)"""
        resource = self._resource()

        def attempt(timeout_ms):
            row = self._detail_disk_row(resource, node_name, dev_path)
            resource.expect(row).to_have_count(0, timeout=timeout_ms)
        resource.retry_with_reload(attempt, timeout)
        return True
