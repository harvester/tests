*** Settings ***
Documentation    Harvester Support page: links, kubeconfig and support bundle.
...    UI-only: `./run.sh -S gui`.
Test Tags        dashboard    support    ui    ui-only

Resource    ../../../keywords/variables.resource
Resource    ../../../keywords/common.resource
Resource    ../../../keywords/dashboard.resource

Suite Setup       Set up test environment
Suite Teardown    Tear down test environment
Test Teardown     Common Test Teardown


*** Test Cases ***
Test Support Page Links
    [Tags]    p2
    Given Support page is opened
    Then Support link should point to    Docs    https://docs.harvesterhci.io
    And Support link should point to    Forums    https://forums.rancher.com/c/harvester/
    And Support link should point to    Slack    https://slack.rancher.io
    And Support link should point to    File an Issue
    ...    https://github.com/harvester/harvester/issues/new/choose

Test Download KubeConfig
    [Tags]    p1
    Given Support page is opened
    ${file}    ${kubeconfig}=    When KubeConfig is downloaded from support page
    Then Should Be Equal    ${file}    local.yaml
    And Downloaded kubeconfig should be valid    ${kubeconfig}

Test Generate Support Bundle Without Description
    [Tags]    p2    negative
    Given Support page is opened
    When Support bundle is generated    description=${EMPTY}
    Then Support bundle error should be shown    "Description" is required
    And Support bundle dialog is closed

Test Download Support Bundle
    [Tags]    p1    slow
    [Documentation]    Generating a bundle takes minutes and collects logs from
    ...    every node (SUPPORT_BUNDLE_TIMEOUT, default 1200 s).
    Given Support page is opened
    ${file}    ${dirs}    ${files}=    When Support bundle is downloaded    UI test bundle
    Then Should Match Regexp    ${file}    ^supportbundle.*\\.zip$
    And Should Be True    ${dirs} > 0    msg=Support bundle ${file} has no directories
    And Should Be True    ${files} > 0    msg=Support bundle ${file} has no files
