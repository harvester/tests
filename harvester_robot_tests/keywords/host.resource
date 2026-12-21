*** Settings ***
Documentation    Host/Node Keywords
Library          Collections
Library          ../libs/keywords/common_keywords.py
Library          ../libs/keywords/host_keywords.py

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
        # The disk may not be in the Longhorn node spec yet right after provisioning
        Wait Until Keyword Succeeds    ${WAIT_TIMEOUT}    ${RETRY_INTERVAL}
            ...    host_keywords.add_lh_node_disk_tag    ${node}    ${disk}    ${tag}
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

# ---- host settings: user actions (selected strategy) ----
Host custom name and console URL are set
    [Arguments]    ${node_name}    ${custom_name}    ${console_url}
    [Documentation]    UI: Hosts > Edit Config > Basics
    host_keywords.set host custom name and console url    ${node_name}    ${custom_name}    ${console_url}

Host custom name is set in YAML
    [Arguments]    ${node_name}    ${custom_name}
    [Documentation]    UI-only: Hosts > Edit YAML, add the custom-name annotation
    host_keywords.set host custom name in yaml    ${node_name}    ${custom_name}

# ---- host settings: checks (selected strategy) ----
Host should be shown with custom name
    [Arguments]    ${node_name}    ${custom_name}    ${timeout}=${WAIT_TIMEOUT}
    host_keywords.wait for host custom name    ${node_name}    ${custom_name}    ${timeout}

Host console URL should be
    [Arguments]    ${node_name}    ${expected_url}
    ${actual}=    host_keywords.get host console url    ${node_name}
    Should Be Equal    ${actual}    ${expected_url}    msg=Host ${node_name} has console URL ${actual}

# ---- host disks: user actions (selected strategy) ----
Host disk is added
    [Arguments]    ${node_name}    ${dev_path}    ${engine}=LonghornV2
    [Documentation]    UI: Hosts > Edit Config > Storage > Add Disk, pick the provisioner
    host_keywords.add host disk    ${node_name}    ${dev_path}    ${engine}

Host disk is removed
    [Arguments]    ${node_name}    ${dev_path}
    [Documentation]    UI: Hosts > Edit Config > Storage, remove the disk
    host_keywords.remove host disk    ${node_name}    ${dev_path}

# ---- host disks: checks (selected strategy) ----
Host disk should be provisioned
    [Arguments]    ${node_name}    ${dev_path}    ${engine}=LonghornV2    ${timeout}=${WAIT_TIMEOUT}
    host_keywords.wait for host disk provisioned    ${node_name}    ${dev_path}    ${engine}    ${timeout}

Host disk should be removed
    [Arguments]    ${node_name}    ${dev_path}    ${timeout}=${WAIT_TIMEOUT}
    host_keywords.wait for host disk removed    ${node_name}    ${dev_path}    ${timeout}

# ---- host settings: cleanup (API) ----
Host custom name and console URL are cleared
    [Arguments]    ${node_name}
    host_keywords.clear host custom name and console url via api    ${node_name}

Host IPv6 State Should Match Install Choice
    [Documentation]    Per node: /oem/harvester.config, kernel sysctl (runtime and
    ...    drop-in), management device address and NetworkManager profile agree.
    ...    Also the post-upgrade check: IPv4-only nodes upgraded from v1.9 must end
    ...    with kernel IPv6 disabled.
    ${failures}=    host_keywords.get_host_ipv6_state_failures
    Should Be Empty    ${failures}    Host IPv6 state mismatch:\n${{"\n".join($failures)}}

Node Pod CIDRs Should Follow IP Family
    [Documentation]    Dual-stack nodes get one IPv4 and one IPv6 pod CIDR, IPv4-only
    ...    nodes just IPv4. The same applies to the node internal IP annotation.
    ${failures}=    host_keywords.get_node_pod_cidr_failures
    Should Be Empty    ${failures}    Node IP family mismatch:\n${{"\n".join($failures)}}

All Nodes Should Share The Same IP Family Choice
    [Documentation]    Mixed dual-stack / IPv4-only clusters are unsupported.
    ${failures}=    host_keywords.get_ip_family_mismatch_failures
    Should Be Empty    ${failures}    ${{"\n".join($failures)}}
