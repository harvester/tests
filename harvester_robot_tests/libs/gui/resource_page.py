"""
ResourcePage: base page object for a Harvester resource. Most resources
share the same list page and create/edit form,
so libs/<component>/gui.py only adds the resource-specific fields.

Covers user actions (When steps) and what the user sees (Then steps).
Test setup and cleanup never come here: they use the API (crd/rest).
"""

import re

from gui.components import LabeledSelect, PromptRemove, SortableTable
from utility.utility import logging

HARVESTER_CLUSTER_PATH = "harvester/c/local"


class ResourcePage:
    """List and create/edit pages of one Harvester resource type"""

    def __init__(self, session, resource_type):
        """
        Args:
            session: gui.session.GUISession
            resource_type: dashboard type, e.g. 'harvesterhci.io.keypair'
        """
        self.session = session
        self.page = session.page
        self.expect = session.expect
        self.resource_type = resource_type
        self.list_path = f"{HARVESTER_CLUSTER_PATH}/{resource_type}"
        # Steve API collection the dashboard calls on save/delete
        self.api_path = f"/v1/harvester/{resource_type}s"
        self.table = SortableTable(self.page, self.expect)

    # ---- navigation ----
    def goto_list(self):
        self.page.goto(self.session.url(self.list_path))
        self.expect(self.table.search_box).to_be_visible()

    def goto_create(self):
        self.page.goto(self.session.url(f"{self.list_path}/create"))
        self.expect(self.textbox("Name")).to_be_editable()

    def goto_detail(self, name, namespace):
        """The resource's detail (View Config) page"""
        self.page.goto(self.session.url(f"{self.list_path}/{namespace}/{name}"))
        self.expect(self.page.get_by_role("heading", level=1)).to_contain_text(name)

    # ---- form ----
    def textbox(self, label):
        return self.page.get_by_role("textbox", name=label, exact=True)

    def fill_name_namespace_description(self, name, namespace=None, description=None):
        if namespace:
            LabeledSelect(self.page).select(namespace)
        self.textbox("Name").fill(name)
        if description:
            self.textbox("Description").fill(description)

    def save(self, button="Create", expected_status=201):
        """Click the form's submit button and assert the API response"""
        with self.page.expect_response(
                lambda r: r.request.method in ("POST", "PUT") and self.api_path in r.url
        ) as resp:
            self.page.get_by_role("button", name=button, exact=True).click()
        response = resp.value
        if response.status != expected_status:
            raise AssertionError(
                f"Saving {self.resource_type} failed: HTTP {response.status} "
                f"(expected {expected_status}): {response.text()[:500]}")
        # The dashboard returns to the list page once the save went through
        self.expect(self.page).to_have_url(re.compile(rf".*/{re.escape(self.list_path)}$"))
        return response.json()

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
