*** Settings ***
Documentation    Add and remove a Longhorn V2 disk on a host.
...    ("Check Add disk"). `./run.sh -S gui` adds/removes the disk in the UI
...    (Edit Config > Storage) and checks the host's Storage tab; crd/rest
...    patch and read the blockdevice. Needs a free (unprovisioned) disk and
...    the Longhorn V2 data engine, otherwise every test is skipped. The disk
...    is released through the API after each test, also when it fails.
Test Tags        host    storage    lhv2    ui

Resource    ../../../keywords/variables.resource
Resource    ../../../keywords/common.resource
Resource    ../../../keywords/host.resource
Resource    ../../../keywords/setting.resource
Resource    ../../../keywords/storage.resource
Library     pabot.PabotLib

Suite Setup       Local Suite Setup
Suite Teardown    Local Suite Teardown
Test Teardown     Release Disk


*** Variables ***
# Dynamic Variables
&{DISK_BY_NODE}    &{EMPTY}
${NODE_NAME}       ${EMPTY}
${DEV_PATH}        ${EMPTY}


*** Test Cases ***
Test Add Host Disk With Longhorn V2
    [Tags]    p1
    When Host disk is added    ${NODE_NAME}    ${DEV_PATH}    LonghornV2
    Then Host disk should be provisioned    ${NODE_NAME}    ${DEV_PATH}    LonghornV2

Test Remove Host Disk
    [Tags]    p1
    Given Provision Storages With LHv2 Data Engine    ${DISK_BY_NODE}
    And Wait Until Storages Are Provisioned    ${DISK_BY_NODE}
    When Host disk is removed    ${NODE_NAME}    ${DEV_PATH}
    Then Host disk should be removed    ${NODE_NAME}    ${DEV_PATH}


*** Keywords ***
Local Suite Setup
    # Serialize with other suites using free disks, released in the teardown
    Acquire Lock    ${LHV2_DISK_LOCK}
    Set up test environment
    ${lhv2_enabled}=    Run Keyword And Return Status    LHv2 Data Engine Is Enabled
    Skip If    not ${lhv2_enabled}    Longhorn V2 data engine is not enabled
    ${found}    ${disks}=    Run Keyword And Ignore Error    Get Available NVMe Disks
    Skip If    '${found}' != 'PASS'    No unprovisioned disk on any host
    ${node}=    Evaluate    next(iter($disks))
    ${bd}=    storage_keywords.get_blockdevice    ${disks}[${node}]    ${LONGHORN_NAMESPACE}
    Set Suite Variable    &{DISK_BY_NODE}    ${node}=${disks}[${node}]
    Set Suite Variable    ${NODE_NAME}    ${node}
    Set Suite Variable    ${DEV_PATH}    ${bd}[spec][devPath]
    Set Suite Metadata    Disk    ${NODE_NAME}:${DEV_PATH}

Local Suite Teardown
    Tear down test environment
    Run Keyword And Ignore Error    Release Lock    ${LHV2_DISK_LOCK}

Release Disk
    # The disk is shared: always release it, also when the test failed.
    Run Keyword And Ignore Error    Release Storages    ${DISK_BY_NODE}
    Common Test Teardown
