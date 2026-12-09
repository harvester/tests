*** Settings ***
Documentation    Host/Node Keywords
Library          Collections
Library          ../libs/keywords/common_keywords.py
Library          ../libs/keywords/host_keywords.py

*** Variables ***
# Set by Harvester on a Longhorn node when it disables scheduling for a host removal
${LONGHORN_NODE_CLEANUP_ANNOTATION}    harvesterhci.io/longhorn-node-cleanup-disabled-scheduling
# Test-owned finalizer that keeps a deleted Kubernetes node visible while it is being removed
${HOST_REMOVAL_HOLD_FINALIZER}         robot.harvesterhci.io/hold-host-removal

*** Keywords ***
Get node ${node_id}
    ${node_name}=    get_node_by_index    ${node_id}
    RETURN    ${node_name}

Cluster has at least ${count} nodes
    [Documentation]    Verify cluster has minimum number of nodes
    ${node_count}=    get_node_count
    Should be true    ${node_count} >= ${count}    Cluster only has ${node_count} nodes, need at least ${count}

Get cluster node count
    [Documentation]    Get the total number of nodes in the cluster, including
    ...    witness nodes. This matches what Harvester's addon webhook counts,
    ...    so suites can decide at runtime whether a multi-node-only test applies.
    ...    Named "cluster node count" rather than "node count" so it cannot be
    ...    confused with the embedded-argument keyword `Get node ${node_id}`.
    ${node_count}=    host_keywords.get_node_count
    RETURN    ${node_count}

Power on node ${node_id}
    [Documentation]    Power on a node using external script
    ${node_name}=    get_node_by_index    ${node_id}
    ${node_ip}=      get_node_ip    ${node_name}
    power_on_node    ${node_name}    ${node_ip}

Power off node ${node_id}
    [Documentation]    Power off a node using external script
    ${node_name}=    get_node_by_index    ${node_id}
    ${node_ip}=      get_node_ip    ${node_name}
    power_off_node    ${node_name}    ${node_ip}

Reboot node ${node_id}
    [Documentation]    Reboot a node using external script
    ${node_name}=    get_node_by_index    ${node_id}
    ${node_ip}=      get_node_ip    ${node_name}
    reboot_node    ${node_name}    ${node_ip}

Wait for node ${node_id} ready
    [Documentation]    Wait for node to be in Ready state
    ${node_name}=    get_node_by_index    ${node_id}
    wait_for_node_ready    ${node_name}

Wait for node ${node_id} to be marked as down
    [Documentation]    Wait for node to be marked as NotReady
    ${node_name}=    get_node_by_index    ${node_id}
    wait_for_node_down    ${node_name}

Drain node ${node_id}
    [Documentation]    Drain workloads from node
    ${node_name}=    get_node_by_index    ${node_id}
    drain_node    ${node_name}

Uncordon node ${node_id}
    [Documentation]    Mark node as schedulable
    ${node_name}=    get_node_by_index    ${node_id}
    uncordon_node    ${node_name}

Cordon node ${node_id}
    [Documentation]    Mark node as unschedulable
    ${node_name}=    get_node_by_index    ${node_id}
    cordon_node    ${node_name}

Enable node ${node_id} scheduling
    [Documentation]    Enable scheduling on node
    ${node_name}=    get_node_by_index    ${node_id}
    enable_node_scheduling    ${node_name}

Disable node ${node_id} scheduling
    [Documentation]    Disable scheduling on node
    ${node_name}=    get_node_by_index    ${node_id}
    disable_node_scheduling    ${node_name}

Enable node ${node_id} default disk
    [Documentation]    Enable default disk on node
    ${node_name}=    get_node_by_index    ${node_id}
    enable_node_default_disk    ${node_name}

Disable node ${node_id} default disk
    [Documentation]    Disable default disk on node
    ${node_name}=    get_node_by_index    ${node_id}
    disable_node_default_disk    ${node_name}

Get node ${node_id} status
    [Documentation]    Get current status of node
    ${node_name}=    get_node_by_index    ${node_id}
    ${status}=       get_node_status    ${node_name}
    RETURN    ${status}

Node ${node_id} should be ready
    [Documentation]    Verify node is in Ready state
    ${node_name}=    get_node_by_index    ${node_id}
    ${status}=       get_node_status    ${node_name}
    Should be equal    ${status}    Ready    Node ${node_name} is not Ready

Node ${node_id} should be not ready
    [Documentation]    Verify node is not in Ready state
    ${node_name}=    get_node_by_index    ${node_id}
    ${status}=       get_node_status    ${node_name}
    Should not be equal    ${status}    Ready    Node ${node_name} is Ready

Record VM ${vm_id} current node
    [Documentation]    Store current node of VM for later comparison
    ${vm_name}=     generate_name_with_suffix    vm    ${vm_id}
    ${node_name}=   get_vm_node    ${vm_name}
    Set test variable    ${ORIGINAL_VM_NODE}    ${node_name}

Wait for VM ${vm_id} to migrate to different node
    [Documentation]    Wait for VM to migrate away from original node
    [Arguments]    ${timeout}=600
    ${vm_name}=    generate_name_with_suffix    vm    ${vm_id}
    wait_for_vm_migration_from_node    ${vm_name}    ${ORIGINAL_VM_NODE}    ${timeout}

Check VM ${vm_id} not on node ${node_id}
    [Documentation]    Verify VM is not running on specified node
    ${vm_name}=     generate_name_with_suffix    vm    ${vm_id}
    ${node_name}=   get_node_by_index    ${node_id}
    ${current_node}=    get_vm_node    ${vm_name}
    Should not be equal    ${current_node}    ${node_name}    VM ${vm_name} is still on node ${node_name}

Get healthy node names
    [Documentation]    Get list of all healthy (Ready) nodes
    ${node_names}=    get_healthy_nodes
    RETURN    ${node_names}

Cleanup test resources and restore nodes
    [Documentation]    Clean up resources and ensure all nodes are restored
    Cleanup test resources
    Restore all nodes

List Standard Nodes
    [Documentation]    Get list of standard nodes
    ${node_names}=    host_keywords.get_standard_nodes
    RETURN    ${node_names}

List Control Plane Nodes
    [Documentation]    Get list of nodes labelled control-plane (or master)
    ${node_names}=    host_keywords.get_control_plane_nodes
    RETURN    ${node_names}

List Worker Nodes
    [Documentation]    Get list of nodes without a control-plane/master label
    ${node_names}=    host_keywords.get_worker_nodes
    RETURN    ${node_names}

Get node resource utilization
    [Arguments]    ${node_name}
    [Documentation]    Get a node's requests-based CPU/memory utilization, measured the
    ...    same way the descheduler's LowNodeUtilization strategy measures it.
    ...    Returns a dict with cpu_percent, memory_percent and the underlying
    ...    allocatable/requested/available absolutes.
    ${utilization}=    host_keywords.get_node_resource_utilization    ${node_name}
    RETURN    ${utilization}

Cordon node named
    [Arguments]    ${node_name}
    [Documentation]    Mark a node unschedulable by name. The index-based
    ...    `Cordon node ${node_id}` keyword cannot be used when the node was chosen
    ...    at runtime (e.g. "the node not running the workload").
    host_keywords.cordon_node    ${node_name}

Uncordon node named
    [Arguments]    ${node_name}
    [Documentation]    Mark a node schedulable again by name
    host_keywords.uncordon_node    ${node_name}

Count Standard Nodes
    [Documentation]    Get list of standard nodes
    ${node_names}=    host_keywords.get_standard_nodes
    ${node_count}=    Get Length    ${node_names}
    RETURN    ${node_count}

Tag Storages
    [Arguments]    ${tag}    ${disk_by_node}
    FOR    ${node}    ${disk}    IN    &{disk_by_node}
        host_keywords.add_lh_node_disk_tag    ${node}    ${disk}    ${tag}
        Wait Until Keyword Succeeds    ${WAIT_TIMEOUT}    ${RETRY_INTERVAL}
            ...    host_keywords.is_lh_node_disk_tag_present    ${node}    ${disk}    ${tag}
    END

Cordon all the standard nodes except named ${node_name}
    [Documentation]    Cordon every standard node except ${node_name}
    ${nodes}=    List Standard Nodes
    ${cordoned}=    Create List
    FOR    ${node}    IN    @{nodes}
        IF    '${node}' != '${node_name}'
            Cordon node named    ${node}
            Append To List    ${cordoned}    ${node}
        END
    END
    Log    Cordoned ${cordoned}; only ${node_name} is schedulable
    RETURN    ${cordoned}

# Host removal and Longhorn node cleanup (harvester/harvester#12534)
Host ${node_name} should be removable
    [Documentation]    Fail unless the host exists, is not a control-plane node and is
    ...    not the only node of the cluster
    ${exists}=    host_keywords.node_exists    ${node_name}
    Should Be True    ${exists}    Host ${node_name} does not exist
    ${control_plane_nodes}=    List Control Plane Nodes
    Should Not Contain    ${control_plane_nodes}    ${node_name}
    ...    Host ${node_name} is a control-plane node, pick a worker host to remove
    ${node_count}=    Get cluster node count
    Should Be True    ${node_count} > 1    Cannot remove the only host of the cluster

Longhorn node ${node_name} should allow scheduling
    ${allowed}=    host_keywords.get_lh_node_allow_scheduling    ${node_name}
    Should Be True    ${allowed}    Scheduling is disabled on Longhorn node ${node_name}

Longhorn node ${node_name} should not be marked for removal
    ${value}=    host_keywords.get_lh_node_annotation
    ...    ${node_name}    ${LONGHORN_NODE_CLEANUP_ANNOTATION}
    Should Be Empty    ${value}
    ...    Longhorn node ${node_name} has ${LONGHORN_NODE_CLEANUP_ANNOTATION}=${value}

Longhorn node ${node_name} scheduling should be disabled for removal
    ${allowed}=    host_keywords.get_lh_node_allow_scheduling    ${node_name}
    Should Not Be True    ${allowed}    Scheduling is still enabled on Longhorn node ${node_name}
    ${value}=    host_keywords.get_lh_node_annotation
    ...    ${node_name}    ${LONGHORN_NODE_CLEANUP_ANNOTATION}
    Should Be Equal    ${value}    true
    ...    Longhorn node ${node_name} is missing ${LONGHORN_NODE_CLEANUP_ANNOTATION}=true

Wait until Longhorn node ${node_name} scheduling is disabled for removal
    Wait Until Keyword Succeeds    ${WAIT_TIMEOUT}    ${RETRY_INTERVAL}
    ...    Longhorn node ${node_name} scheduling should be disabled for removal

Longhorn node ${node_name} scheduling stays disabled for ${duration}
    [Documentation]    Check that nothing enables scheduling again while the host is
    ...    being removed
    Longhorn node ${node_name} scheduling should be disabled for removal
    Sleep    ${duration}
    Longhorn node ${node_name} scheduling should be disabled for removal

Longhorn nodes of existing hosts should not be marked for removal
    [Documentation]    Read-only: every host that is not being removed has a Longhorn
    ...    node that Harvester did not mark for removal and that Longhorn does not
    ...    report as KubernetesNodeGone
    @{nodes}=    host_keywords.list_nodes
    FOR    ${node}    IN    @{nodes}
        ${node_name}=    Set Variable    ${node}[name]
        ${deleting}=    host_keywords.is_node_being_deleted    ${node_name}
        IF    ${deleting}    CONTINUE
        ${exists}=    host_keywords.lh_node_exists    ${node_name}
        Should Be True    ${exists}    Host ${node_name} has no Longhorn node
        Longhorn node ${node_name} should not be marked for removal
        ${reason}=    host_keywords.get_lh_node_ready_reason    ${node_name}
        Should Not Be Equal    ${reason}    KubernetesNodeGone
        ...    Longhorn reports the Kubernetes node of host ${node_name} as gone
    END

Evict Longhorn node ${node_name}
    host_keywords.set_lh_node_eviction_requested    ${node_name}    ${True}

Longhorn node ${node_name} should have no replicas or engines
    ${counts}=    host_keywords.count_lh_node_replicas_and_engines    ${node_name}
    Should Be Equal As Integers    ${counts}[replicas]    0
    ...    ${counts}[replicas] replicas are still on Longhorn node ${node_name}
    Should Be Equal As Integers    ${counts}[engines]    0
    ...    ${counts}[engines] engines are still on Longhorn node ${node_name}

Wait until Longhorn node ${node_name} has no replicas or engines
    Wait Until Keyword Succeeds    ${WAIT_TIMEOUT}    ${RETRY_INTERVAL}
    ...    Longhorn node ${node_name} should have no replicas or engines

Hold removal of host ${node_name}
    [Documentation]    Add a test-owned finalizer, so that the Kubernetes node stays
    ...    visible with a deletion timestamp after it is deleted
    host_keywords.add_node_finalizer    ${node_name}    ${HOST_REMOVAL_HOLD_FINALIZER}

Release removal of host ${node_name}
    host_keywords.remove_node_finalizer    ${node_name}    ${HOST_REMOVAL_HOLD_FINALIZER}

Delete host ${node_name}
    [Documentation]    Delete the Kubernetes node of the host, as Hosts > Delete does
    host_keywords.delete_node    ${node_name}

Host ${node_name} should be being deleted
    ${deleting}=    host_keywords.is_node_being_deleted    ${node_name}
    Should Be True    ${deleting}    Host ${node_name} has no deletion timestamp

Wait until host ${node_name} is being deleted
    Wait Until Keyword Succeeds    ${WAIT_TIMEOUT}    ${RETRY_INTERVAL}
    ...    Host ${node_name} should be being deleted

Host ${node_name} should not exist
    ${exists}=    host_keywords.node_exists    ${node_name}
    Should Not Be True    ${exists}    Host ${node_name} still exists

Wait until host ${node_name} is deleted
    Wait Until Keyword Succeeds    ${WAIT_TIMEOUT}    ${RETRY_INTERVAL}
    ...    Host ${node_name} should not exist

Longhorn node ${node_name} should not exist
    ${exists}=    host_keywords.lh_node_exists    ${node_name}
    Should Not Be True    ${exists}    Longhorn node ${node_name} still exists

Wait until Longhorn node ${node_name} is deleted
    Wait Until Keyword Succeeds    ${WAIT_TIMEOUT}    ${RETRY_INTERVAL}
    ...    Longhorn node ${node_name} should not exist

Restore host ${node_name} after an aborted removal
    [Documentation]    Teardown: always drop the test finalizer; if the host was not
    ...    deleted, cancel the Longhorn eviction and uncordon it again
    IF    '${node_name}' == '${EMPTY}'    RETURN
    Run Keyword And Ignore Error    Release removal of host ${node_name}
    ${exists}=    host_keywords.node_exists    ${node_name}
    ${deleting}=    host_keywords.is_node_being_deleted    ${node_name}
    IF    ${exists} and not ${deleting}
        Run Keyword And Ignore Error
        ...    host_keywords.set_lh_node_eviction_requested    ${node_name}    ${False}
        Run Keyword And Ignore Error    Uncordon node named    ${node_name}
    END

Create Longhorn node ${node_name} for a missing host
    [Documentation]    Create a Longhorn node without disks for a host name that has no
    ...    Kubernetes node, like the Longhorn node left behind by an earlier host removal
    ${exists}=    host_keywords.node_exists    ${node_name}
    Should Not Be True    ${exists}    Host ${node_name} exists
    host_keywords.create_lh_node    ${node_name}

Delete Longhorn node ${node_name}
    host_keywords.delete_lh_node    ${node_name}
