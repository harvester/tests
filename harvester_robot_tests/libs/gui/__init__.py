"""
Harvester GUI layer for HARVESTER_OPERATION_STRATEGY=gui (Playwright).

session.py        browser per suite, fresh context per test, trace on failure
resource_page.py  base page object for a Harvester resource's list/create pages
components/       Rancher dashboard widgets (ported from harvester-ui-tests
                  utils/components), shared by every resource page
"""
