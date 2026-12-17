"""
ResourcePage: base page object for a Harvester resource. Most resources
share the same list page and create/edit form,
so libs/<component>/gui.py only adds the resource-specific fields.

Covers user actions (When steps) and what the user sees (Then steps).
Test setup and cleanup never come here: they use the API (crd/rest).
"""

import re
import time

from gui.components.labeled_select import LabeledSelect
from gui.components.prompt_remove import PromptRemove
from gui.components.sortable_table import SortableTable
from gui.components.yaml_editor import YamlEditor
from utility.utility import logging

HARVESTER_CLUSTER_PATH = "harvester/c/local"


class ResourcePage:
    """List and create/edit pages of one Harvester resource type"""

    def __init__(self, session, resource_type, api_type=None):
        """
        Args:
            session: gui.session.GUISession
            resource_type: dashboard type, e.g. 'harvesterhci.io.keypair'
            api_type: Steve API type when it differs (hosts save as 'node')
        """
        self.session = session
        self.page = session.page
        self.expect = session.expect
        self.resource_type = resource_type
        self.list_path = f"{HARVESTER_CLUSTER_PATH}/{resource_type}"
        # Steve API collection the dashboard calls on save/delete
        self.api_path = f"/v1/harvester/{api_type or resource_type}s"
        self.table = SortableTable(self.page, self.expect)

    # ---- navigation ----
    def goto_list(self):
        self.page.goto(self.session.url(self.list_path))
        self.expect(self.table.search_box).to_be_visible()

    def goto_create(self):
        self.page.goto(self.session.url(f"{self.list_path}/create"))
        self.expect(self.textbox("Name")).to_be_editable()

    def _id_path(self, name, namespace=None):
        return f"{self.list_path}/{namespace}/{name}" if namespace else f"{self.list_path}/{name}"

    def goto_detail(self, name, namespace=None):
        """The resource's detail (View Config) page"""
        self.page.goto(self.session.url(self._id_path(name, namespace)))
        self.expect(self.page.get_by_role("heading", level=1)).to_contain_text(name)

    def goto_edit(self, name, namespace=None):
        """The resource's Edit Config form"""
        self.page.goto(self.session.url(f"{self._id_path(name, namespace)}?mode=edit"))
        self.expect(self.page.get_by_role("button", name="Save", exact=True)).to_be_enabled()

    # ---- form ----
    def textbox(self, label):
        return self.page.get_by_role("textbox", name=label, exact=True)

    def fill_name_namespace_description(self, name, namespace=None, description=None):
        if namespace:
            LabeledSelect(self.page).select(namespace)
        self.textbox("Name").fill(name)
        if description:
            self.textbox("Description").fill(description)

    def save(self, button="Create", expected_status=201, api_path=None, wait_for_list=True):
        """Click the form's submit button and assert the API response.

        api_path: wait for this API collection instead of the resource's own,
        for forms whose change under test is saved to another resource (e.g.
        a host's disks are saved to its blockdevices).
        wait_for_list: wait until the dashboard returns to the list page.
        """
        api_path = api_path or self.api_path
        with self.page.expect_response(
                lambda r: r.request.method in ("POST", "PUT") and api_path in r.url
        ) as resp:
            self.page.get_by_role("button", name=button, exact=True).click()
        response = resp.value
        if response.status != expected_status:
            raise AssertionError(
                f"Saving {self.resource_type} failed: HTTP {response.status} "
                f"(expected {expected_status}): {response.text()[:500]}")
        if wait_for_list:
            self.expect_list_page()
        return response.json()

    def expect_list_page(self, timeout_ms=None):
        """The dashboard returns to the list page once a save went through"""
        self.expect(self.page).to_have_url(re.compile(rf".*/{re.escape(self.list_path)}$"),
                                           timeout=timeout_ms)

    @staticmethod
    def retry_with_reload(attempt, timeout_s, attempt_s=15):
        """Run `attempt(timeout_ms)` until it passes or `timeout_s` is over.

        For state some pages show only on load (e.g. a host's Storage tab):
        `attempt` opens the page and makes one Playwright assertion with the
        given timeout; a failed attempt reopens the page, like a user would.
        """
        deadline = time.time() + timeout_s
        while True:
            try:
                return attempt(attempt_s * 1000)
            except AssertionError:
                if time.time() >= deadline:
                    raise

    # ---- list checks ----
    def row_state_should_be(self, name, namespace, state, timeout_ms=None):
        """Wait until the row's State cell shows `state` (the list updates live)"""
        self.goto_list()
        self.table.search(name)
        cell = self.table.row(name, namespace).get_by_role("cell", name=state, exact=True)
        self.expect(cell).to_be_visible(timeout=timeout_ms)

    def row_should_be_gone(self, name, namespace, timeout_ms=None):
        self.goto_list()
        self.table.search(name)
        self.expect(self.table.row(name, namespace)).to_have_count(0, timeout=timeout_ms)

    # ---- list actions ----
    def edit_yaml(self, name, namespace=None):
        """Open the row action "Edit YAML" and return the editor"""
        self.click_row_action(name, namespace, "Edit YAML")
        return YamlEditor(self.page, self.expect)

    def click_row_action(self, name, namespace, action):
        self.goto_list()
        self.table.search(name)
        self.table.click_action(name, action, namespace)

    def delete(self, name, namespace):
        """Delete through the row action menu and the remove prompt"""
        self.click_row_action(name, namespace, "Delete")
        with self.page.expect_response(
                lambda r: r.request.method == "DELETE" and self.api_path in r.url) as resp:
            PromptRemove(self.page).confirm()
        status = resp.value.status
        assert status in (200, 204), \
            f"Delete {self.resource_type} {namespace}/{name} failed: HTTP {status}"
        logging(f"Deleted {self.resource_type} {namespace}/{name} from UI")
