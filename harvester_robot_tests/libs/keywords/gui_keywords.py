"""
GUI Keywords - browser session lifecycle for HARVESTER_OPERATION_STRATEGY=gui
"""
import os
import sys

# Add the path to the utility module
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../'))) # noqa E402
from robot.api import logger # noqa E402
from constant import HarvesterOperationStrategy # noqa E402
from utility.utility import get_operation_strategy # noqa E402
from gui.session import ( # noqa E402
    close_gui_session, get_gui_session, has_gui_session, init_gui_session,
)


class gui_keywords:
    """Layer 3: GUI session keywords"""

    def init_gui_session(self, endpoint, username, password):
        """Open a browser and log in to the Harvester UI.

        No-op unless HARVESTER_OPERATION_STRATEGY=gui, so the browser and
        the components always follow the same setting.
        """
        if get_operation_strategy() != HarvesterOperationStrategy.GUI:
            return
        init_gui_session(endpoint, username, password)

    def close_gui_session(self):
        """Close the browser"""
        close_gui_session()

    def finish_gui_test(self, name, status):
        """Close the test's browser context; on FAIL embed a screenshot and
        link the Playwright trace in log.html.

        No-op when no browser session is open, so it is safe to call from
        teardowns shared with the CRD/REST strategies.
        """
        if not has_gui_session():
            return
        try:
            artifacts = get_gui_session().finish_test(name, status == "FAIL")
        except Exception as e:
            logger.warn(f"Could not save GUI artifacts: {e}")
            return
        if artifacts:
            logger.info(
                f'Page: {artifacts["url"]}<br>'
                f'Trace: <a href="{artifacts["trace"]}">{artifacts["trace"]}</a> '
                f'(open with <code>playwright show-trace</code>)<br>'
                f'<a href="{artifacts["screenshot"]}">'
                f'<img src="{artifacts["screenshot"]}" width="800px"></a>', html=True)
