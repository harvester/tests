"""SideNav: the dashboard's left menu ("Secondary menu")"""

import re

HOME_PATH = "harvester/c/local/harvesterhci.io.dashboard"


class SideNav:
    def __init__(self, page, expect):
        self.page = page
        self.expect = expect
        self.nav = page.get_by_role("navigation", name="Secondary menu")

    def link(self, item):
        return self.nav.get_by_role("link", name=item, exact=True)

    def open(self, item, groups=()):
        """Click a menu item, first opening its groups in order, e.g.
        open("Cluster Flows", ["Monitoring & Logging", "Logging"]).
        Groups behave as an accordion, so a group is only clicked while the
        item is still hidden (clicking an open group would close it).
        """
        target = self.link(item)
        for group in groups:
            if target.is_visible():
                break
            self.nav.get_by_role("button", name=group, exact=True).click()
        self.expect(target).to_be_visible()
        href = target.get_attribute("href")
        target.click()
        return href

    def heading(self):
        return self.page.get_by_role("heading", level=1).first

    @staticmethod
    def url_pattern(href):
        return re.compile(rf".*{re.escape(href)}$")
