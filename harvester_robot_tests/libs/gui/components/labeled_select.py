"""LabeledSelect: the dashboard's vue-select dropdown (e.g. Namespace)"""


class LabeledSelect:
    def __init__(self, page, scope=None):
        """
        Args:
            page: Playwright page
            scope: locator containing exactly one select (defaults to the page)
        """
        self.page = page
        self.scope = scope or page

    def select(self, option):
        self.scope.get_by_role("combobox", name="Search for option").click()
        self.page.get_by_role("listbox").get_by_role("option", name=option, exact=True).click()
