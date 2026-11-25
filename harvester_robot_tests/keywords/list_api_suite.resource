*** Settings ***
Documentation    Suite-level keywords of tests/regression/api/test_list_api.robot. They use
...              its suite variables, set by `Local Suite Setup`.
Library          ../libs/keywords/list_api_keywords.py
Resource         variables.resource
Resource         common.resource
Resource         configmap.resource
Resource         virtualmachine.resource
Resource         list_api.resource


*** Variables ***
# Suite variables of test_list_api.robot: the namespace of the VMs, the prefix of
# the namespaces of the namespace queries, the namespace of the config maps and
# the label of the groups
${VM_NS}                    ${EMPTY}
${NS_PREFIX}                ${EMPTY}
${CM_NS}                    ${EMPTY}
@{CM_NAMES}
${GROUP_LABEL}              harvester.test.io/ssp-group
${GROUP_LABEL_FIELD}        metadata.labels[${GROUP_LABEL}]


*** Keywords ***
VM List Path
    [Arguments]    ${pod}=${NONE}
    [Documentation]    The VM list of ${VM_NS}. With ${pod}, the list of that API server replica.
    IF    $pod is None    RETURN    ${VM_PATH}/${VM_NS}
    ${path}=    API Server Pod Path    ${pod}    ${VM_PATH}/${VM_NS}
    RETURN    ${path}

VM Query Should Return
    [Arguments]    ${names}    ${ignore_order}=${FALSE}    ${pod}=${NONE}    &{params}
    [Documentation]    The VM list of ${VM_NS} with &{params} holds the VMs ${names}, in this
    ...    order unless ${ignore_order} is true. With ${pod}, the list of that replica.
    ${expected}=    Prefixed IDs    ${VM_NS}    @{names}
    ${path}=    VM List Path    ${pod}
    Query IDs Should Be    ${path}    ${expected}    ${ignore_order}    &{params}

Wait Until VM Query Returns
    [Arguments]    ${names}    ${ignore_order}=${TRUE}    ${pod}=${NONE}    &{params}
    [Documentation]    `VM Query Should Return`, retried: the cache needs a moment for a change
    Wait Until Keyword Succeeds    2 min    3 s
    ...    VM Query Should Return    ${names}    ${ignore_order}    ${pod}    &{params}

VMs should be indexed
    [Arguments]    ${names_by_display_name}
    [Documentation]    The cache has the status and the display name of the VMs of ${VM_NS}:
    ...    sorted by display name they are ${names_by_display_name}
    VM Query Should Return    ${names_by_display_name}    filter=${STOPPED}    sort=${DISPLAY_NAME_FIELD}

VM Should Be Listed
    [Arguments]    ${name}    ${listed}=${TRUE}    &{params}
    [Documentation]    The VM list of ${VM_NS} with &{params} has the VM ${name}, or has not
    ...    if ${listed} is false
    ${result}=    Query    ${VM_PATH}/${VM_NS}    &{params}
    ${is_listed}=    Evaluate    $VM_NS + '/' + $name in $result['ids']
    Should Be Equal    ${is_listed}    ${listed}

Delete VM And Wait Until Gone
    [Arguments]    ${name}
    [Documentation]    Delete the VM of ${VM_NS} and wait until the list no longer has it
    VM is deleted    ${name}    ${VM_NS}
    Wait Until Keyword Succeeds    2 min    3 s    VM Should Be Listed    ${name}    ${FALSE}

Delete VMs And Wait Until Gone
    [Arguments]    @{names}
    [Documentation]    `Delete VM And Wait Until Gone` for every VM of ${names}
    FOR    ${name}    IN    @{names}
        Delete VM And Wait Until Gone    ${name}
    END

Test VM Config
    [Documentation]    &{config} of `Stopped VM is created` for a VM of ${VM_NS} that boots
    ...    from a container disk, so no image is needed
    &{config}=    Create Dictionary    namespace=${VM_NS}    container_image=${CONTAINER_DISK_IMAGE}
    RETURN    ${config}

Namespace Group Labels
    [Arguments]    ${group}
    [Documentation]    The labels of a namespace or config map in the group ${group}
    &{labels}=    Create Dictionary    ${GROUP_LABEL}=${group}
    RETURN    ${labels}

Create Namespaces For Queries
    [Arguments]    @{groups}
    [Documentation]    One namespace <prefix>-<N> per group of ${groups}, with the group
    ...    label. Sets ${NS_PREFIX}.
    ${prefix}=    Generate Unique Name    ssp-ns
    Set Suite Variable    ${NS_PREFIX}    ${prefix}
    FOR    ${index}    ${group}    IN ENUMERATE    @{groups}    start=1
        ${labels}=    Namespace Group Labels    ${group}
        Namespace is created    ${NS_PREFIX}-${index}    ${labels}
    END

Namespace Names
    [Arguments]    @{indexes}
    [Documentation]    The names <prefix>-<N> of the namespaces of `Create Namespaces For Queries`
    ${names}=    Evaluate    ['${NS_PREFIX}-' + str(i) for i in $indexes]
    RETURN    ${names}

Namespaces should be listed
    [Arguments]    ${names}
    [Documentation]    The namespace list has exactly the namespaces ${names} of the prefix
    Query IDs Should Be    ${NAMESPACE_PATH}    ${names}    filter=metadata.name~${NS_PREFIX}    sort=metadata.name

Restore Namespace Groups
    [Arguments]    ${names}    ${groups}
    [Documentation]    Set the group label of the namespaces ${names} back to ${groups}
    FOR    ${name}    ${group}    IN ZIP    ${names}    ${groups}
        ${labels}=    Namespace Group Labels    ${group}
        Namespace labels are updated through the Harvester API    ${name}    ${labels}
    END

Delete Namespaces For Queries
    [Arguments]    ${count}
    [Documentation]    Delete the ${count} namespaces of `Create Namespaces For Queries`
    FOR    ${index}    IN RANGE    1    ${count} + 1
        Run Keyword And Ignore Error    Namespace is deleted    ${NS_PREFIX}-${index}
    END

Create Config Maps For Lookups
    [Arguments]    &{groups}
    [Documentation]    A namespace with one config map per name of ${groups}, with the
    ...    group label unless the group is empty. Sets ${CM_NS} and ${CM_NAMES}.
    ${ns}=    Generate Unique Name    ssp-lookup
    Set Suite Variable    ${CM_NS}    ${ns}
    ${names}=    Get Dictionary Keys    ${groups}    sort_keys=${FALSE}
    Set Suite Variable    ${CM_NAMES}    ${names}
    Namespace is created    ${CM_NS}
    FOR    ${name}    ${group}    IN    &{groups}
        ${labels}=    Run Keyword If    $group    Namespace Group Labels    ${group}
        Config map is created    ${name}    ${CM_NS}    ${labels}
    END

Config maps should be listed
    [Documentation]    The config map list of ${CM_NS} has the config maps of
    ...    `Create Config Maps For Lookups`, the ones Kubernetes adds aside
    Config Maps Should Be    ${CM_NAMES}    metadata.name~cm-

Config Maps Should Be
    [Arguments]    ${names}    ${filter}=${NONE}
    [Documentation]    The config map list of ${CM_NS}, sorted by name and filtered by
    ...    ${filter} if given, holds ${names}
    ${expected}=    Prefixed IDs    ${CM_NS}    @{names}
    Query IDs Should Be    ${CONFIGMAP_PATH}/${CM_NS}    ${expected}
    ...    filter=${filter}    sort=metadata.name

Close Subscription And Delete VM
    [Arguments]    ${name}
    [Documentation]    Teardown of the watch tests: close the subscription, delete the VM of ${VM_NS}
    Subscription is closed
    Run Keyword And Ignore Error    VM is deleted    ${name}    ${VM_NS}
