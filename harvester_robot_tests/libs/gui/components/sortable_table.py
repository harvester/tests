"""SortableTable: the dashboard's resource list table"""

import re


class SortableTable:
    def __init__(self, page, expect):
        self.page = page
        self.expect = expect
        self.search_box = page.get_by_role("searchbox", name="Filter table results")

    @staticmethod
    def _id(name, namespace=None):
        return f"{namespace}/{name}" if namespace else name

    def row(self, name, namespace=None):
        """Row of exactly namespace/name, matched by its accessible checkbox"""
        checkbox = self.page.get_by_role(
            "checkbox", name=f"Select {self._id(name, namespace)}", exact=True)
        return self.page.get_by_role("row").filter(has=checkbox)

    def search(self, text):
        self.search_box.fill(text)
        # The filter is debounced: wait until it applied, otherwise the table
        # re-renders under the next click (e.g. detaching an open action menu)
        body_rows = self.page.get_by_role("row").filter(
            has=self.page.get_by_role("checkbox", name=re.compile(r"^Select (?!all)")))
        self.expect(body_rows.filter(has_not_text=text)).to_have_count(0)

    def click_action(self, name, action, namespace=None):
        """Open the row's action menu and click an item (e.g. Clone, Delete)"""
        self.page.get_by_role(
            "button", name=f"More actions - {self._id(name, namespace)}", exact=True).click()
        # Item names start with an icon-font glyph, e.g. " Delete"
        item = re.compile(rf"^\W*{re.escape(action)}$")
        self.page.get_by_role("menu").get_by_role("menuitem", name=item).click()
