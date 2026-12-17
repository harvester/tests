"""
Playwright browser session for the GUI operation strategy.

One browser and one login per Robot process (= per suite under pabot). Every
test gets a fresh browser context, created on first use and seeded with
the saved login (storage state), so tests never share page state. Common
Test Teardown calls finish_test(): on failure it keeps a screenshot and a
Playwright trace in <output dir>/gui-artifacts/, then closes the context.
Open a trace with `playwright show-trace <file>.zip`.

Configuration (environment variables, all optional):
    UI_BROWSER   chromium (default) | firefox | webkit
    UI_HEADLESS  true (default) | false - set false to watch the run locally
    UI_SLOW_MO   delay in ms between Playwright actions (default 0)
    UI_TIMEOUT   default action/assertion timeout in seconds (default 30)
"""

import os
import re

from gui.pages.login_page import LoginPage
from utility.utility import logging

_gui_session = None

UI_ARTIFACT_DIR = "gui-artifacts"
LOGIN_TIMEOUT_MS = 60000
VIEWPORT = {"width": 1920, "height": 1080}


def _env_bool(name, default):
    return os.getenv(name, str(default)).strip().lower() in ("1", "true", "yes")


def _safe_filename(text):
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", text).strip("_")[:120]


def _output_dir():
    """Robot's ${OUTPUT DIR}, so artifacts land next to log.html"""
    try:
        from robot.libraries.BuiltIn import BuiltIn
        return BuiltIn().get_variable_value("${OUTPUT DIR}") or os.getcwd()
    except Exception:
        return os.getcwd()


class GUISession:
    """A browser logged in to the Harvester dashboard"""

    def __init__(self, endpoint, username, password):
        from playwright.sync_api import sync_playwright, expect

        self.base_url = f"{endpoint.rstrip('/')}/dashboard"
        self.expect = expect
        self.timeout_ms = int(float(os.getenv("UI_TIMEOUT", "30")) * 1000)
        expect.set_options(timeout=self.timeout_ms)
        self._context = None
        self._page = None
        self._storage_state = None
        browser_name = os.getenv("UI_BROWSER", "chromium").strip().lower()

        self._playwright = sync_playwright().start()
        try:
            browser_type = getattr(self._playwright, browser_name, None)
            if browser_type is None:
                raise ValueError(f"Unsupported UI_BROWSER: {browser_name} "
                                 "(use chromium, firefox or webkit)")
            self.browser = browser_type.launch(
                headless=_env_bool("UI_HEADLESS", True),
                slow_mo=int(os.getenv("UI_SLOW_MO", "0")))
            self._login(username, password)
        except Exception:
            self.close()
            raise

    def _new_context(self, **kwargs):
        context = self.browser.new_context(ignore_https_errors=True, viewport=VIEWPORT,
                                           accept_downloads=True, **kwargs)
        context.set_default_timeout(self.timeout_ms)
        return context

    def _login(self, username, password):
        """Log in once and keep the session cookies for the per-test contexts"""
        logging(f"Logging in to Harvester UI {self.base_url} as {username}")
        context = self._new_context()
        try:
            login = LoginPage(context.new_page(), self.expect, self.base_url)
            login.goto()
            login.login(username, password, timeout_ms=LOGIN_TIMEOUT_MS)
            self._storage_state = context.storage_state()
        except Exception as e:
            # Playwright's call log echoes fill() values; never leak the password.
            message = str(e).replace(password, "***") if password else str(e)
            raise AssertionError(f"Harvester UI login failed: {message}") from None
        finally:
            context.close()

    def _open_test_context(self, logged_in):
        self._context = self._new_context(
            storage_state=self._storage_state if logged_in else None)
        self._context.tracing.start(screenshots=True, snapshots=True, sources=False)
        self._page = self._context.new_page()

    @property
    def page(self):
        """The current test's page; opens a fresh, logged-in context on first use"""
        if self._page is None:
            self._open_test_context(logged_in=True)
        return self._page

    def open_logged_out_page(self):
        """Start the current test in a fresh context without the saved login
        (for login/logout tests). Must be the test's first browser step."""
        if self._page is not None:
            raise RuntimeError("open_logged_out_page() must run before any other "
                               "browser step of the test")
        self._open_test_context(logged_in=False)
        return self._page

    def url(self, path):
        """Absolute dashboard URL for a path like 'harvester/c/local/...'"""
        return f"{self.base_url}/{path.lstrip('/')}"

    def finish_test(self, name, failed):
        """Close the test's context. On failure keep a screenshot and trace.

        Returns:
            dict of artifact paths relative to ${OUTPUT DIR} (empty if none)
        """
        if self._context is None:
            return {}
        artifacts = {}
        try:
            if failed:
                base = os.path.join(UI_ARTIFACT_DIR, _safe_filename(name))
                artifacts["url"] = self._page.url
                artifacts["screenshot"] = f"{base}.png"
                self._page.screenshot(path=os.path.join(_output_dir(), f"{base}.png"),
                                      full_page=True)
                artifacts["trace"] = f"{base}.zip"
                self._context.tracing.stop(path=os.path.join(_output_dir(), f"{base}.zip"))
            else:
                self._context.tracing.stop()
        finally:
            self._context.close()
            self._context = None
            self._page = None
        return artifacts

    def close(self):
        try:
            if self._context is not None:
                self._context.close()
            if getattr(self, "browser", None):
                self.browser.close()
            self._playwright.stop()
        except Exception as e:
            logging(f"Error while closing browser: {e}", level="WARNING")


def init_gui_session(endpoint, username, password):
    """Start the shared browser and log in (replaces an existing session)"""
    global _gui_session
    close_gui_session()
    _gui_session = GUISession(endpoint, username, password)
    logging("Harvester GUI session initialized successfully")
    return _gui_session


def get_gui_session():
    """Get the shared browser session"""
    if _gui_session is None:
        raise RuntimeError("Harvester GUI session not initialized. "
                           "Run 'Set up test environment' with "
                           "HARVESTER_OPERATION_STRATEGY=gui first.")
    return _gui_session


def has_gui_session():
    return _gui_session is not None


def close_gui_session():
    global _gui_session
    if _gui_session is not None:
        _gui_session.close()
        _gui_session = None
