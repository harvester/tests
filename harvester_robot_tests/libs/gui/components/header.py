"""Header: the dashboard's top bar (logo, user menu)"""


class Header:
    def __init__(self, page):
        self.page = page
        self.banner = page.get_by_role("banner")
        self.logo = self.banner.get_by_role("img", name="Logo")

    def open_user_menu(self):
        self.banner.get_by_role("button", name="Open user menu").click()
        return self.page.get_by_role("menu", name="User menu")

    def logout(self):
        self.open_user_menu().get_by_role("menuitem", name="Log Out").click()
