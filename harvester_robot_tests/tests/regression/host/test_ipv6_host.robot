*** Settings ***
Documentation    Host level IPv6 state must follow the install-time IP family choice
...              (dual-stack IPv4-first, harvester/harvester#10755).
...
...              Source of truth is `install.ipfamilies` in /oem/harvester.config on
...              each node: absent or ["IPv4"] means IPv4-only (kernel IPv6 disabled),
...              ["IPv4", "IPv6"] means dual-stack.
...
...              Also run after an upgrade from v1.9: IPv4-only nodes must end up
...              with kernel IPv6 disabled.
Test Tags        regression    host    ipv6    dualstack

Resource         ../../../keywords/variables.resource
Resource         ../../../keywords/common.resource
Resource         ../../../keywords/host.resource

Suite Setup      Set up test environment
Test Teardown    Common Test Teardown


*** Test Cases ***
Host IPv6 Matches Install Choice
    [Tags]    p0
    [Documentation]    Config, sysctl runtime and drop-in, management device address
    ...    and NetworkManager profile agree on every node.
    Then Host IPv6 State Should Match Install Choice

Node Pod CIDRs Follow IP Family
    [Tags]    p0
    [Documentation]    Internal IP annotation and podCIDRs hold the expected families.
    Then Node Pod CIDRs Should Follow IP Family

Cluster Is Homogeneous
    [Tags]    p0
    [Documentation]    All nodes share the same IP family choice.
    Then All Nodes Should Share The Same IP Family Choice
