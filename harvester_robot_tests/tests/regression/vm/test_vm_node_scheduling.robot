*** Settings ***
Documentation    VM Node Scheduling Live Update Test Cases
...    https://github.com/harvester/harvester/issues/12529
...    Changing the node scheduling of a running, live-migratable VM must not
...    require a restart. KubeVirt syncs the new rules to the running VMI, and
...    Harvester live-migrates the VM when the node it runs on no longer
...    matches them.
...    Requires a cluster with at least 2 nodes.
Test Tags        virtualmachines    regression    requires-12529

Resource    ../../../keywords/variables.resource
Resource    ../../../keywords/common.resource
Resource    ../../../keywords/image.resource
Resource    ../../../keywords/virtualmachine.resource
Resource    ../../../keywords/host.resource

Suite Setup       Local Suite Setup
Suite Teardown    Local Suite Teardown
Test Teardown     Common Test Teardown


*** Variables ***
# Dynamic Variables
${IMG_NAME}        ${EMPTY}
${VM_NAME}         ${EMPTY}
# Time to wait for a node scheduling change to be picked up and the
# migration to finish
${MIGRATION_TIMEOUT}    300
# Time to watch that the VM is not moved when it doesn't have to be
${SETTLE_TIME}          45s


*** Test Cases ***
Pin Running VM To Another Node Live-Migrates It
    [Tags]    p1
    [Documentation]    Pinning a running VM to another node with "Run VM on
    ...    specific node" (kubernetes.io/hostname node selector) live-migrates
    ...    the VM to that node, without the RestartRequired condition.
    ${node_count}=    Get cluster node count
    Skip If    ${node_count} < 2    Requires at least 2 nodes

    VM should be running    ${VM_NAME}
    ${source_node}=    Get VM node    ${VM_NAME}
    ${target_node}=    Get Another Node    ${source_node}

    When VM is pinned to node    ${VM_NAME}    ${target_node}
    Then VM should be moved off node    ${VM_NAME}    ${source_node}    timeout=${MIGRATION_TIMEOUT}
    And VM should be running on node    ${VM_NAME}    ${target_node}
    And VM should not require a restart    ${VM_NAME}

Remove Node Pin Keeps Running VM In Place
    [Tags]    p1
    [Documentation]    Removing the node pin of a running VM doesn't move it:
    ...    the node it runs on still matches the (now looser) rules.
    ${node_count}=    Get cluster node count
    Skip If    ${node_count} < 2    Requires at least 2 nodes

    VM should be running    ${VM_NAME}
    ${node}=    Get VM node    ${VM_NAME}
    VM is pinned to node    ${VM_NAME}    ${node}
    Sleep    ${SETTLE_TIME}    reason=Give Harvester time to (not) start a migration
    VM should be running on node    ${VM_NAME}    ${node}

    When VM node pin is removed    ${VM_NAME}
    Sleep    ${SETTLE_TIME}    reason=Give Harvester time to (not) start a migration
    Then VM should be running on node    ${VM_NAME}    ${node}
    And VM should not require a restart    ${VM_NAME}


*** Keywords ***
Get Another Node
    [Arguments]    ${node_name}
    [Documentation]    Return the name of a node other than ${node_name}
    ${first}=    Get node 0
    IF    '${first}' != '${node_name}'    RETURN    ${first}
    ${second}=    Get node 1
    RETURN    ${second}

Local Suite Setup
    ${suffix}=    Generate Unique Name
    Set Suite Variable    ${IMG_NAME}    img-${suffix}
    Set Suite Variable    ${VM_NAME}     vm-${suffix}
    Set up test environment
    Image is available for VM creation    ${IMG_NAME}    ${OPENSUSE_IMAGE_URL}
    VM is created    ${VM_NAME}    ${IMG_NAME}    1    2Gi
    VM should be running    ${VM_NAME}

Local Suite Teardown
    Run Keyword If All Tests Passed    Delete Suite Resources
    Run Keyword If Any Tests Failed    Log Variables

Delete Suite Resources
    Run Keyword And Ignore Error    VM is deleted    ${VM_NAME}
    Run Keyword And Ignore Error    Delete image by name    ${IMG_NAME}
