*** Settings ***
Documentation    Dashboard Keywords: UI-only screens (login, navigation, support).
...    They need HARVESTER_OPERATION_STRATEGY=gui; suites using them are
...    tagged `ui-only`, which run.sh excludes from crd/rest runs.
Library    ../libs/keywords/dashboard_keywords.py

Resource    variables.resource
Resource    common.resource


*** Keywords ***
# ---- login ----
Login page is opened
    [Documentation]    Fresh browser context without a login, on the login page
    dashboard_keywords.open login page logged out

User logs in
    [Arguments]    ${username}=${HARVESTER_USERNAME}    ${password}=${HARVESTER_PASSWORD}
    dashboard_keywords.submit login    ${username}    ${password}

User is logged in
    [Documentation]    Given-step: log in through the login page
    Login page is opened
    User logs in
    Harvester home page should be shown

User logs out
    dashboard_keywords.logout from user menu

Harvester home page should be shown
    dashboard_keywords.harvester home page should be shown

Login error should be shown
    [Arguments]    ${message}=Invalid username or password
    dashboard_keywords.login error should be shown    ${message}

Logged out message should be shown
    dashboard_keywords.logged out message should be shown

# ---- navigation ----
Harvester home page is opened
    dashboard_keywords.open home page

User opens menu item
    [Arguments]    ${item}    @{groups}
    [Documentation]    Click ${item} in the side menu, opening its menu ${groups}
    ...    first (e.g. Cluster Flows inside Monitoring & Logging > Logging)
    ${href}=    dashboard_keywords.open menu item    ${item}    @{groups}
    Set Test Variable    ${MENU_ITEM_HREF}    ${href}

Menu item page should be shown
    [Arguments]    ${heading}
    [Documentation]    The URL matches the clicked menu link and the page heading ${heading}
    dashboard_keywords.menu page should be shown    ${MENU_ITEM_HREF}    ${heading}

Product logo should match
    [Arguments]    ${pattern}
    dashboard_keywords.product logo source should match    ${pattern}

# ---- support ----
Support page is opened
    dashboard_keywords.open support page

Support link should point to
    [Arguments]    ${name}    ${url}
    dashboard_keywords.support link should point to    ${name}    ${url}

KubeConfig is downloaded from support page
    ${file}    ${kubeconfig}=    dashboard_keywords.download kubeconfig from support page
    RETURN    ${file}    ${kubeconfig}

Downloaded kubeconfig should be valid
    [Arguments]    ${kubeconfig}
    Should Be Equal    ${kubeconfig}[kind]    Config
    Should Not Be Empty    ${kubeconfig}[clusters]
    Should Contain    ${kubeconfig}[clusters][0][cluster][server]    ${HARVESTER_ENDPOINT}

Support bundle is generated
    [Arguments]    ${description}=${EMPTY}
    dashboard_keywords.generate support bundle    ${description}

Support bundle error should be shown
    [Arguments]    ${message}
    dashboard_keywords.support bundle error should be shown    ${message}

Support bundle dialog is closed
    dashboard_keywords.close support bundle dialog

Support bundle is downloaded
    [Arguments]    ${description}    ${timeout}=${SUPPORT_BUNDLE_TIMEOUT}
    ${file}    ${dirs}    ${files}=    dashboard_keywords.download support bundle
    ...    ${description}    ${timeout}
    RETURN    ${file}    ${dirs}    ${files}
