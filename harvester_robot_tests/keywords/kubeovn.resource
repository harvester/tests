*** Settings ***
Documentation    KubeOVN Keywords - Reusable keywords for KubeOVN operations
Library          ../libs/keywords/kubeovn_vpc_keywords.py
Library          ../libs/keywords/kubeovn_subnet_keywords.py
Library          ../libs/keywords/kubeovn_vpc_nat_gateway_keywords.py
Library          Process
Library          ../libs/keywords/kubeovn_keywords.py
Library          ../libs/keywords/addon_keywords.py
Resource         variables.resource
Resource         common.resource
Resource         addon.resource
Resource         pod.resource


*** Variables ***
${KUBEOVN_ADDON_NAME}               kubeovn-operator
${OVN_CENTRAL_SELECTOR}             app=ovn-central
${KUBE_OVN_CONTROLLER_SELECTOR}     app=kube-ovn-controller


*** Keywords ***

### KubeOVN Addon Keywords ###
#

Initial KubeOVN Addon State Is Captured
    [Arguments]    ${addon_name}
    [Documentation]    Capture and store initial state of the addon
    ${initial_state}=    addon.Get Initial State    ${addon_name}
    Set Suite Variable    ${INITIAL_STATE_KUBEOVN}    ${initial_state}
    Log    Captured initial addon state: ${initial_state}

KubeOVN Addon Is Enabled
    [Arguments]    ${addon_name}
    [Documentation]    Enable the KubeOVN addon and wait for deployment
    ${is_enabled}=    addon.Is Enabled    ${addon_name}
    Run Keyword If    not ${is_enabled}    addon.Enable    ${addon_name}
    addon.Wait For Enabled    ${addon_name}    timeout=900
    Log    KubeOVN addon ${addon_name} is enabled

KubeOVN Controller Pods Should Be Running
    [Documentation]    Verify kubeovn-controller pods are running
    pod.Wait For Pods Running
    ...     ${KUBEOVN_NAMESPACE}
    ...     ${KUBEOVN_CONTROLLER_LABEL}
    ...     timeout=900
    Log    All kubeovn-controller pods are running in ${KUBEOVN_NAMESPACE}

KubeOVN Monitor Pods Should Be Running
    [Documentation]    Verify kubeovn-monitor pods are running
    pod.Wait For Pods Running
    ...     ${KUBEOVN_NAMESPACE}
    ...     ${KUBEOVN_MONITOR_LABEL}
    ...     timeout=900
    Log    All kubeovn-monitor pods are running in ${KUBEOVN_NAMESPACE}

KubeOVN Webhook Pods Should Be Running
    [Documentation]    Verify kubeovn-webhook pods are running
    pod.Wait For Pods Running
    ...     ${KUBEOVN_NAMESPACE}
    ...     ${KUBEOVN_WEBHOOK_LABEL}
    ...     timeout=900
    Log    All kubeovn-webhook pods are running in ${KUBEOVN_NAMESPACE}

KubeOVN CNI Pods Should Be Running
    [Documentation]    Verify kubeovn CNI pods are running
    pod.Wait For Pods Running
    ...     ${KUBEOVN_NAMESPACE}
    ...     ${KUBEOVN_CNI_LABEL}
    ...     timeout=900
    Log    All kubeovn-cni pods are running in ${KUBEOVN_NAMESPACE}

KubeOVN OVN Central Pods Should Be Running
    [Documentation]    Verify kubeovn OVN central pods are running
    pod.Wait For Pods Running
    ...     ${KUBEOVN_NAMESPACE}
    ...     ${KUBEOVN_OVN_CENTRAL_LABEL}
    ...     timeout=900
    Log    All kubeovn ovn-central pods are running in ${KUBEOVN_NAMESPACE}

KubeOVN OVS Pods Should Be Running
    [Documentation]    Verify kubeovn OVSpods are running
    pod.Wait For Pods Running
    ...     ${KUBEOVN_NAMESPACE}
    ...     ${KUBEOVN_OVS_LABEL}
    ...     timeout=900
    Log    All kubeovn ovs pods are running in ${KUBEOVN_NAMESPACE}

KubeOVN Pinger Pods Should Be Running
    [Documentation]    Verify kubeovn-pinger pods are running
    pod.Wait For Pods Running
    ...     ${KUBEOVN_NAMESPACE}
    ...     ${KUBEOVN_PINGER_LABEL}
    ...     timeout=900
    Log    All kubeovn pinger pods are running in ${KUBEOVN_NAMESPACE}

### KubeOVN VPC Keywords ###
#

Create KubeOVN VPC
    [Arguments]    ${vpc_name}    &{kwargs}
    [Documentation]    Create a KubeOVN VPC
    kubeovn_vpc_keywords.Create VPC    ${vpc_name}    &{kwargs}

Delete KubeOVN VPC
    [Arguments]    ${vpc_name}
    [Documentation]    Delete KubeOVN VPC
    kubeovn_vpc_keywords.Delete VPC    ${vpc_name}

KubeOVN VPC Should Exist
    [Arguments]    ${vpc_name}
    [Documentation]    Check hat the KubeOVN VPC vpc_name exists
    ${vpc}=    kubeovn_vpc_keywords.Get VPC    ${vpc_name}
    Should Not Be Empty    ${vpc}

KubeOVN VPC Should Not Exist
    [Arguments]    ${vpc_name}
    [Documentation]    Check hat the KubeOVN VPC vpc_name does not exist
    ${vpc}=    kubeovn_vpc_keywords.Get VPC    ${vpc_name}
    Should Be Empty    ${vpc}

KubeOVN VPC is Created
    [Arguments]    ${name}    &{kwargs}
    [Documentation]    Create KubeOVN VPC
    ${vpc}=    kubeovn_vpc_keywords.Get VPC    ${name}
    Run Keyword If    ${vpc} is None
    ...    Create KubeOVN VPC    ${name}    &{kwargs}

KubeOVN VPC is Deleted
    [Arguments]    ${name}
    [Documentation]    Delete KubeOVN VPC
    ${vpc}=    kubeovn_vpc_keywords.Get VPC    ${name}
    Run Keyword If    ${vpc} is not None
    ...    Delete KubeOVN VPC    ${name}

KubeOVN VPC Should be Active
    [Arguments]    ${vpc_name}
    [Documentation]    Check that the KubeOVN VPC vpc_name is active
    ${vpc_status}=    kubeovn_vpc_keywords.Get VPC Status   ${vpc_name}
    Should Be True    ${vpc_status}

### KubeOVN Subnet Keywords ###
#

Create KubeOVN Subnet
    [Arguments]    ${subnet_name}    &{kwargs}
    [Documentation]    Create KubeOVN Subnet
    kubeovn_subnet_keywords.Create Subnet    ${subnet_name}    &{kwargs}

Delete KubeOVN Subnet
    [Arguments]    ${name}
    [Documentation]    Delete KubeOVN Subnet
    kubeovn_subnet_keywords.Delete Subnet    ${name}

KubeOVN Subnet Should Exist
    [Arguments]    ${subnet_name}
    [Documentation]    Check hat the KubeOVN Subnet subnet_name exists
    ${subnet}=    kubeovn_subnet_keywords.Get Subnet    ${subnet_name}
    Should Not Be Empty    ${subnet}

KubeOVN Subnet Should Not Exist
    [Arguments]    ${subnet_name}
    [Documentation]    Check hat the KubeOVN Subnet subnet_name does not exist
    ${subnet}=    kubeovn_subnet_keywords.Get Subnet    ${subnet_name}
    Should Be Empty    ${subnet}

KubeOVN Subnet is Created
    [Arguments]    ${name}    &{kwargs}
    [Documentation]    Create KubeOVN Subnet
    ${subnet}=    kubeovn_subnet_keywords.Get Subnet    ${name}
    Run Keyword If    ${subnet} is None
    ...    Create KubeOVN Subnet    ${name}    &{kwargs}

KubeOVN Subnet is Deleted
    [Arguments]    ${name}
    [Documentation]    Delete KubeOVN Subnet
    ${subnet}=    kubeovn_subnet_keywords.Get Subnet    ${name}
    Run Keyword If    ${subnet} is not None
    ...    Delete KubeOVN Subnet    ${name}

KubeOVN Subnet Should Have VPC
    [Arguments]    ${subnet_name}    ${vpc_name}
    [Documentation]    Check hat the KubeOVN Subnet is in the specified VPC
    ${subnet}=    kubeovn_subnet_keywords.Get Subnet    ${subnet_name}
    Should Be Equal    ${subnet['spec']['subnet']}    ${vpc_name}

### KubeOVN VPC NAT Gateway Keywords ###
#

Create KubeOVN VPC NAT Gateway
    [Arguments]    ${name}    &{kwargs}
    [Documentation]    Create a KubeOVN VPC NAT Gateway
    kubeovn_vpc_nat_gateway_keywords.Create VPC NAT Gateway    ${name}    &{kwargs}

Delete KubeOVN VPC NAT Gateway
    [Arguments]    ${name}    &{kwargs}
    [Documentation]    Delete a KubeOVN VPC NAT Gateway
    kubeovn_vpc_nat_gateway_keywords.Delete VPC NAT Gateway    ${name}    &{kwargs}

KubeOVN VPC NAT Gateway is Created
    [Arguments]    ${name}    &{kwargs}
    [Documentation]    Ensure the KubeOVN VPC NAT Gateway Exists
    ${gateway}=    kubeovn_vpc_nat_gateway_keywords.Get VPC NAT Gateway    ${name}
    Run Keyword If    ${gateway} is None
    ...    Create KubeOVN VPC NAT Gateway    ${name}    &{kwargs}

KubeOVN VPC NAT Gateway is Deleted
    [Arguments]    ${name}
    [Documentation]    Ensure the KubeOVN VPC NAT Gateway is deleted
    ${gateway}=    kubeovn_vpc_nat_gateway_keywords.Get VPC NAT Gateway    ${name}
    Run Keyword If    ${gateway} is not None
    ...    Delete KubeOVN VPC NAT Gateway    ${name}


### Kube-OVN ovn-central Placement Keywords ###
#
Kube-OVN Addon Should Be Enabled
    [Documentation]    Skip the calling suite when the kubeovn-operator addon is
    ...    not enabled; the suite never enables addons on its own.
    ${enabled}=    addon_keywords.is_addon_enabled    ${KUBEOVN_ADDON_NAME}
    Skip If    not ${enabled}    The ${KUBEOVN_ADDON_NAME} addon is not enabled on this cluster
    ${exists}=    kubeovn_keywords.configuration_exists
    Skip If    not ${exists}    The kube-ovn Configuration has not been created yet

Get Master Nodes Label
    ${label}=    kubeovn_keywords.get_master_nodes_label
    RETURN    ${label}

Get OVN Central Nodes Label
    ${label}=    kubeovn_keywords.get_ovn_central_nodes_label
    RETURN    ${label}

Set OVN Central Nodes Label
    [Arguments]    ${label}
    [Documentation]    Set spec.ovnCentral.nodesLabel; an empty label removes it.
    kubeovn_keywords.set_ovn_central_nodes_label    ${label}

OVN Central Nodes Label Should Be
    [Arguments]    ${expected}
    kubeovn_keywords.ovn_central_nodes_label_should_be    ${expected}

Get Node IPs Matching Label
    [Arguments]    ${label}
    ${ips}=    kubeovn_keywords.get_node_ips_matching_label    ${label}
    RETURN    ${ips}

Get Node Names Matching Label
    [Arguments]    ${label}
    ${names}=    kubeovn_keywords.get_node_names_matching_label    ${label}
    RETURN    ${names}

Get Witness Node Names
    ${names}=    kubeovn_keywords.get_witness_node_names
    RETURN    ${names}

Configuration Status Should List OVN Central Nodes
    [Arguments]    ${expected_ips}
    kubeovn_keywords.wait_for_ovn_central_node_addresses    ${expected_ips}

Configuration Status Should List Master Nodes
    [Arguments]    ${expected_ips}
    kubeovn_keywords.wait_for_ovn_central_node_addresses    ${expected_ips}
    ...    field=matchingNodeAddresses

OVN Central Should Target Nodes
    [Arguments]    ${label}    ${expected_ips}
    [Documentation]    ovn-central renders one replica per raft member, a
    ...    required node affinity for ${label} and NODE_IPS listing every member.
    kubeovn_keywords.ovn_central_should_target_nodes    ${label}    ${expected_ips}

OVN Clients Should Use Raft Members
    [Arguments]    ${expected_ips}
    [Documentation]    Every OVN client is handed all raft members in OVN_DB_IPS.
    kubeovn_keywords.ovn_db_ips_should_be    Deployment    kube-ovn-controller
    ...    kube-ovn-controller    ${expected_ips}
    kubeovn_keywords.ovn_db_ips_should_be    DaemonSet    ovs-ovn    openvswitch    ${expected_ips}

OVN Central Pods Should Run Only On Nodes
    [Arguments]    ${node_names}
    kubeovn_keywords.pods_should_run_only_on_nodes    ${OVN_CENTRAL_SELECTOR}    ${node_names}

Kube-OVN Controller Should Run Only On Nodes
    [Arguments]    ${node_names}
    [Documentation]    kube-ovn-controller keeps following masterNodesLabel:
    ...    one replica per master node, none Pending.
    ${count}=    Get Length    ${node_names}
    kubeovn_keywords.deployment_replicas_should_be    kube-ovn-controller    ${count}
    kubeovn_keywords.pods_should_run_only_on_nodes    ${KUBE_OVN_CONTROLLER_SELECTOR}    ${node_names}

Raft Members Should Be
    [Arguments]    ${expected_ips}
    [Documentation]    Both the NB and SB raft clusters list exactly the expected
    ...    members and have an elected leader.
    kubeovn_keywords.raft_members_should_be    OVN_Northbound    ${expected_ips}
    kubeovn_keywords.raft_members_should_be    OVN_Southbound    ${expected_ips}

Bootstrap Configuration OVN Central Should Have
    [Arguments]    ${key}    ${expected}
    ${ovn_central}=    kubeovn_keywords.get_bootstrap_ovn_central
    Dictionary Should Contain Key    ${ovn_central}    ${key}
    ...    msg=Bootstrap Configuration ovnCentral has no ${key}: ${ovn_central}
    Should Be Equal As Strings    ${ovn_central}[${key}]    ${expected}

Bootstrap OVN Central Should Tolerate Witness Taint
    kubeovn_keywords.bootstrap_ovn_central_should_tolerate_witness_taint
