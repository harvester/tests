"""LoginPage: the dashboard's local-user login screen"""

import re

HOME_URL = re.compile(r".*/harvester/c/local/.*")


class LoginPage:
    def __init__(self, page, expect, base_url):
        self.page = page
        self.expect = expect
        self.url = f"{base_url}/auth/login"
        self.username = page.get_by_role("textbox", name="Username", exact=True)
        self.password = page.get_by_role("textbox", name="Password", exact=True)
        self.submit = page.get_by_role("button", name="Log in with Local User")

    def goto(self):
        self.page.goto(self.url)
        self.expect(self.submit).to_be_visible()

    def submit_credentials(self, username, password):
        self.username.fill(username)
        self.password.fill(password)
        self.submit.click()

    def login(self, username, password, timeout_ms=None):
        """Log in and wait for the Harvester home page"""
        self.submit_credentials(username, password)
        self.expect(self.page).to_have_url(HOME_URL, timeout=timeout_ms)

    def error_message(self):
        return self.page.get_by_role("alert")

    def logged_out_message(self):
        return self.page.get_by_role("status").filter(has_text="You have been logged out")
