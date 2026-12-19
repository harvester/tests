*** Settings ***
Documentation    LinkMonitor link speed (harvester/harvester#12544)
...              The network controller agent reports the negotiated speed of each
...              link (status.linkStatus[node][].speed, Mb/s), read from
...              /sys/class/net/<link>/speed. The speed is omitted when the kernel
...              reports it as unknown (-1), for example a link without carrier or a
...              virtual NIC that reports no speed. The UI shows it in the cluster
...              network Uplink NIC list and on the host Network tab.
...              Requires SSH_PRIVATE_KEY (host access as rancher) and VLAN_NIC (a
...              spare NIC on every node, as in the storage network suite).
Test Tags        network    linkmonitor

Resource         ../../../keywords/common.resource
Resource         ../../../keywords/network.resource

Suite Setup       Local Suite Setup
Suite Teardown    Common Suite Teardown
Test Teardown     Common Test Teardown


*** Variables ***
${CNET_NAME}    ${EMPTY}


*** Test Cases ***
Test NIC Link Monitor Reports Kernel Link Speed
    [Tags]    p1
    [Documentation]    Every physical NIC in the "nic" link monitor reports the speed the
    ...    kernel reports on its node; NICs with an unknown speed have no speed field.
    Link Monitor Speeds Should Match Hosts    nic

Test Management Link Monitor Reports Kernel Link Speed
    [Tags]    p1
    [Documentation]    The management bond and bridge ("mgmt" link monitor) report the
    ...    speed the kernel reports on each node.
    Link Monitor Speeds Should Match Hosts    mgmt

Test Network Configuration Bond Reports Kernel Link Speed
    [Tags]    p1
    [Documentation]    After a network configuration bonds VLAN_NIC into a cluster network,
    ...    the cluster network link monitor reports the speed of the bond and the
    ...    bridge as the kernel reports them.
    Given Create Cluster Network    ${CNET_NAME}
    And Create VLAN Config    ${CNET_NAME}    ${CNET_NAME}    ${VLAN_NIC}
    And Wait For Cluster Network Ready    ${CNET_NAME}
    Then Link Monitor Speeds Should Match Hosts    ${CNET_NAME}    ${CNET_NAME}-bo    ${CNET_NAME}-br
    [Teardown]    Remove Test Cluster Network


*** Keywords ***
Local Suite Setup
    Set Up Test Environment
    # Cluster network names must stay short (the bond/bridge interface names are
    # capped at 15 chars), so opt into the minute-precision short form.
    ${name}=    Generate Unique Name    qa    precise=${FALSE}
    Set Suite Variable    ${CNET_NAME}    ${name}

Remove Test Cluster Network
    Run Keyword If Test Failed    Log Variables
    Run Keyword And Ignore Error    Delete VLAN Config    ${CNET_NAME}
    Run Keyword And Ignore Error    Delete Cluster Network    ${CNET_NAME}
