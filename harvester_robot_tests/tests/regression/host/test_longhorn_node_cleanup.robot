*** Settings ***
Documentation    Longhorn Node Cleanup After Host Removal
...              Issue harvester/harvester#12534: after a host is removed, Harvester
...              disables scheduling on its Longhorn node while the Kubernetes node is
...              being deleted (marked with the
...              harvesterhci.io/longhorn-node-cleanup-disabled-scheduling annotation),
...              and Longhorn deletes the Longhorn node once the Kubernetes node is gone.
...              A fallback controller does the same for Longhorn nodes whose Kubernetes
...              node is already gone.
...
...              Skip conditions:
...                - Cluster older than v1.10.0 -> cleanup tests skipped (the read-only
...                  test still runs)
...                - HOST_REMOVAL_NODE not set -> host removal test skipped
...
...              DESTRUCTIVE: the host removal test removes the host named by the
...              HOST_REMOVAL_NODE environment variable from the cluster. It must be a
...              worker host (not control-plane) with no running VMs, on a cluster with
...              enough hosts left for the volume replicas. Reinstall the host to join it
...              again afterwards.
Test Tags        regression    host    longhorn

Resource         ../../../keywords/variables.resource
Resource         ../../../keywords/common.resource
Resource         ../../../keywords/host.resource

Suite Setup      Local Suite Setup
Test Teardown    Common Test Teardown


*** Variables ***
# Name of the worker host to remove. Empty skips the destructive test.
${HOST_REMOVAL_NODE}        %{HOST_REMOVAL_NODE=}
# Populated at runtime by the suite setup
${PLACEHOLDER_LH_NODE}      ${EMPTY}
${CLEANUP_SUPPORTED}        ${False}


*** Test Cases ***
Longhorn Nodes Of Existing Hosts Are Not Marked For Removal
    [Tags]    p1
    [Documentation]    Read-only, so it runs on single-node clusters too.
    ...               Steps:
    ...                   1. For every host that is not being removed, check its Longhorn node
    ...               Expected Result:
    ...                   - The Longhorn node exists, has no cleanup annotation, and Longhorn
    ...                     does not report it as KubernetesNodeGone
    Then Longhorn nodes of existing hosts should not be marked for removal

Stale Longhorn Node Of A Missing Host Is Removed
    [Tags]    p1
    [Documentation]    Fallback controller: a Longhorn node left behind by an earlier host
    ...               removal is cleaned up. Does not touch any host.
    ...               Steps:
    ...                   1. Create a Longhorn node without disks for a host name that has
    ...                      no Kubernetes node
    ...               Expected Result:
    ...                   - Longhorn reports it as KubernetesNodeGone, Harvester disables
    ...                     scheduling on it, and the Longhorn node is deleted
    Skip If    not ${CLEANUP_SUPPORTED}    Needs Harvester v1.10.0 or later
    Given Create Longhorn node ${PLACEHOLDER_LH_NODE} for a missing host
    Then Wait until Longhorn node ${PLACEHOLDER_LH_NODE} is deleted
    [Teardown]    Run Keywords
    ...    Delete Longhorn node ${PLACEHOLDER_LH_NODE}
    ...    AND    Common Test Teardown

Removing A Host Disables Scheduling And Deletes Its Longhorn Node
    [Tags]    p0    destructive    multinode
    [Documentation]    DESTRUCTIVE: removes the host HOST_REMOVAL_NODE from the cluster.
    ...               Steps:
    ...                   1. Cordon the host and evict its Longhorn node, and wait until no
    ...                      replica or engine is left on it
    ...                   2. Delete the host, holding the Kubernetes node with a test
    ...                      finalizer
    ...                   3. Check the Longhorn node while the host is being removed
    ...                   4. Release the finalizer
    ...               Expected Result:
    ...                   - While the host is being removed, the Longhorn node has
    ...                     allowScheduling=false and the cleanup annotation, and scheduling
    ...                     is not enabled again
    ...                   - After the Kubernetes node is gone, the Longhorn node is deleted
    Skip If    not ${CLEANUP_SUPPORTED}    Needs Harvester v1.10.0 or later
    Skip If    '${HOST_REMOVAL_NODE}' == '${EMPTY}'
    ...    Set HOST_REMOVAL_NODE to the name of a worker host that may be removed
    Given Host ${HOST_REMOVAL_NODE} should be removable
    And Longhorn node ${HOST_REMOVAL_NODE} should allow scheduling
    And Longhorn node ${HOST_REMOVAL_NODE} should not be marked for removal
    When Cordon node named    ${HOST_REMOVAL_NODE}
    And Evict Longhorn node ${HOST_REMOVAL_NODE}
    And Wait until Longhorn node ${HOST_REMOVAL_NODE} has no replicas or engines
    And Hold removal of host ${HOST_REMOVAL_NODE}
    And Delete host ${HOST_REMOVAL_NODE}
    Then Wait until host ${HOST_REMOVAL_NODE} is being deleted
    And Wait until Longhorn node ${HOST_REMOVAL_NODE} scheduling is disabled for removal
    And Longhorn node ${HOST_REMOVAL_NODE} scheduling stays disabled for 30s
    When Release removal of host ${HOST_REMOVAL_NODE}
    Then Wait until host ${HOST_REMOVAL_NODE} is deleted
    And Wait until Longhorn node ${HOST_REMOVAL_NODE} is deleted
    [Teardown]    Run Keywords
    ...    Restore host ${HOST_REMOVAL_NODE} after an aborted removal
    ...    AND    Common Test Teardown


*** Keywords ***
Local Suite Setup
    Set up test environment
    ${name}=    Generate Unique Name    robot-lhnode
    Set Suite Variable    ${PLACEHOLDER_LH_NODE}    ${name}
    ${supported}=    Cluster Version Is At Least    1.10.0
    Set Suite Variable    ${CLEANUP_SUPPORTED}    ${supported}
