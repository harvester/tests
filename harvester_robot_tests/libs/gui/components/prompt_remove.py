"""PromptRemove: the "Are you sure?" dialog of delete actions"""


class PromptRemove:
    def __init__(self, page):
        self.page = page
        self.dialog = page.get_by_role("dialog")

    def confirm(self, button="Delete"):
        self.dialog.get_by_role("button", name=button, exact=True).click()
