"""
Dashboard Keywords - UI-only screens (login, navigation, support).

These screens have no CRD/REST counterpart, so the keywords call the page
objects in libs/gui/pages directly and need HARVESTER_OPERATION_STRATEGY=gui.
"""
import os
import re
import shutil
import sys
import tempfile

# Add the path to the utility module
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../'))) # noqa E402
from gui.components.header import Header # noqa E402
from gui.pages.login_page import HOME_URL, LoginPage # noqa E402
from gui.pages.side_nav import HOME_PATH, SideNav # noqa E402
from gui.pages.support_page import SupportPage # noqa E402
from gui.session import get_gui_session # noqa E402
from utility.utility import logging # noqa E402


class dashboard_keywords:
    """Layer 3: keywords for UI-only dashboard screens"""

    # The session is looked up per call: Robot instantiates keyword libraries
    # at import time, before Suite Setup has logged in.
    @staticmethod
    def _session():
        return get_gui_session()

    def _login_page(self):
        session = self._session()
        return LoginPage(session.page, session.expect, session.base_url)

    # ---- login ----
    def open_login_page_logged_out(self):
        """Start the test in a fresh browser context without a login"""
        self._session().open_logged_out_page()
        self._login_page().goto()

    def submit_login(self, username, password):
        logging(f"Logging in to the UI as {username}")
        self._login_page().submit_credentials(username, password)

    def harvester_home_page_should_be_shown(self):
        session = self._session()
        session.expect(session.page).to_have_url(HOME_URL)
        session.expect(Header(session.page).logo).to_be_visible()

    def login_error_should_be_shown(self, message):
        session = self._session()
        session.expect(self._login_page().error_message()).to_contain_text(message)
        session.expect(session.page).not_to_have_url(HOME_URL)

    def logout_from_user_menu(self):
        Header(self._session().page).logout()

    def logged_out_message_should_be_shown(self):
        login = self._login_page()
        self._session().expect(login.logged_out_message()).to_be_visible()
        self._session().expect(login.submit).to_be_visible()

    # ---- navigation ----
    def open_home_page(self):
        session = self._session()
        session.page.goto(session.url(HOME_PATH))
        session.expect(Header(session.page).logo).to_be_visible()

    def open_menu_item(self, item, *groups):
        """Open a side menu item; returns the link's href"""
        session = self._session()
        return SideNav(session.page, session.expect).open(item, groups)

    def menu_page_should_be_shown(self, href, heading):
        session = self._session()
        nav = SideNav(session.page, session.expect)
        session.expect(session.page).to_have_url(nav.url_pattern(href))
        session.expect(nav.heading()).to_contain_text(heading)

    def product_logo_source_should_match(self, pattern):
        session = self._session()
        logo = Header(session.page).logo
        session.expect(logo).to_have_attribute("src", re.compile(pattern, re.IGNORECASE))

    # ---- support ----
    def open_support_page(self):
        SupportPage(self._session()).goto()

    def support_link_should_point_to(self, name, url):
        actual = SupportPage(self._session()).link_url(name)
        assert actual == url, f"Support link '{name}' points to {actual}, expected {url}"

    def download_kubeconfig_from_support_page(self):
        """Returns (file name, parsed kubeconfig)"""
        target = tempfile.mkdtemp(prefix="kubeconfig-")
        try:
            return SupportPage(self._session()).download_kubeconfig(target)
        finally:
            shutil.rmtree(target, ignore_errors=True)

    def generate_support_bundle(self, description=""):
        SupportPage(self._session()).generate_bundle(description)

    def support_bundle_error_should_be_shown(self, message):
        session = self._session()
        dialog = SupportPage(session).bundle_dialog
        session.expect(dialog.get_by_text(message)).to_be_visible()
        session.expect(dialog.get_by_role("button", name="Generate")).to_contain_text("Error")

    def close_support_bundle_dialog(self):
        session = self._session()
        dialog = SupportPage(session).bundle_dialog
        dialog.get_by_role("button", name="Close").click()
        session.expect(dialog).to_have_count(0)

    def download_support_bundle(self, description, timeout):
        """Generate and download a bundle; returns (file name, dirs, files)"""
        target = tempfile.mkdtemp(prefix="supportbundle-")
        try:
            return SupportPage(self._session()).download_bundle(
                description, target, int(timeout))
        finally:
            shutil.rmtree(target, ignore_errors=True)
