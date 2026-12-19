*** Settings ***
Documentation    Host Custom Name and Console URL.
...    ("Check edit host", "should insert custom name into YAML").
...    `./run.sh -S gui` edits and checks the host in the UI; crd/rest patch and
...    read the node annotations. Each test restores the shared host through
...    the API in its teardown, also when it fails.
Test Tags        host    ui

Resource    ../../../keywords/variables.resource
Resource    ../../../keywords/common.resource
Resource    ../../../keywords/host.resource

Suite Setup       Local Suite Setup
Suite Teardown    Tear down test environment
Test Teardown     Restore Host Settings


*** Variables ***
# Dynamic Variables
${NODE_NAME}       ${EMPTY}
${CUSTOM_NAME}     ${EMPTY}
${CONSOLE_URL}     https://console.example.com


*** Test Cases ***
Test Edit Host Custom Name And Console URL
    [Tags]    p1
    When Host custom name and console URL are set    ${NODE_NAME}    ${CUSTOM_NAME}    ${CONSOLE_URL}
    Then Host should be shown with custom name    ${NODE_NAME}    ${CUSTOM_NAME}
    And Host console URL should be    ${NODE_NAME}    ${CONSOLE_URL}

Test Edit Host Custom Name In YAML
    [Tags]    p2    ui-only
    [Documentation]    The custom name typed into the host's YAML is applied
    When Host custom name is set in YAML    ${NODE_NAME}    ${CUSTOM_NAME}-yaml
    Then Host should be shown with custom name    ${NODE_NAME}    ${CUSTOM_NAME}-yaml


*** Keywords ***
Local Suite Setup
    Set up test environment
    @{nodes}=    List Standard Nodes
    Set Suite Variable    ${NODE_NAME}    ${nodes}[0]
    ${name}=    Generate Unique Name    host
    Set Suite Variable    ${CUSTOM_NAME}    ${name}

Restore Host Settings
    # The host is shared: always restore it, also when the test failed.
    Run Keyword And Ignore Error    Host custom name and console URL are cleared    ${NODE_NAME}
    Common Test Teardown
