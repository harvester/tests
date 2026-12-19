*** Settings ***
Documentation    Login and logout through the Harvester UI.
...    UI-only: needs `./run.sh -S gui`. Each test starts in a fresh,
...    logged-out browser context.
Test Tags        dashboard    login    ui    ui-only

Resource    ../../../keywords/variables.resource
Resource    ../../../keywords/common.resource
Resource    ../../../keywords/dashboard.resource

Suite Setup       Set up test environment
Suite Teardown    Tear down test environment
Test Teardown     Common Test Teardown


*** Test Cases ***
Test Login With Invalid Password
    [Tags]    p0    negative
    Given Login page is opened
    When User logs in    ${HARVESTER_USERNAME}    not-the-password
    Then Login error should be shown    Invalid username or password

Test Login With Valid Credentials
    [Tags]    p0    smoke
    Given Login page is opened
    When User logs in
    Then Harvester home page should be shown

Test Logout
    [Tags]    p1
    Given User is logged in
    When User logs out
    Then Logged out message should be shown

Test Login After Logout
    [Tags]    p1
    Given User is logged in
    And User logs out
    When User logs in
    Then Harvester home page should be shown
