*** Settings ***
Documentation    CDI image deletion protection for golden and cloned PVCs.
...    Covers harvester/harvester#12011 and PR #12188.
...    Set CDI_STORAGE_CLASS to an existing CDI-capable class, or set
...    CDI_STORAGE_BACKEND=lvm to provision storage for this suite.
...    The suite uses the CRD strategy.
Test Tags        regression    image    cdi    pr-baseline

Resource         ../../../keywords/cdi_storage.resource
Resource         ../../../keywords/common.resource
Resource         ../../../keywords/image.resource
Resource         ../../../keywords/virtualmachine.resource
Resource         ../../../keywords/volume.resource

Suite Setup      Local Suite Setup
Suite Teardown   Local Suite Teardown
Test Teardown    Common Test Teardown


*** Variables ***
${STRATEGY}             %{HARVESTER_OPERATION_STRATEGY=crd}
${DIRECT_IMAGE}         ${EMPTY}
${DIRECT_VM}            ${EMPTY}
${CLONE_IMAGE}          ${EMPTY}
${CLONE_VM}             ${EMPTY}
${CLONE_PVC}            ${EMPTY}
${UNRELATED_PVC}        ${EMPTY}


*** Test Cases ***
Reject Image Deletion While VM Uses Golden PVC
    [Tags]    p0    negative
    [Documentation]    Reproduce the layout used by vm-import-controller with
    ...    its imported label and a direct golden PVC reference. The suite
    ...    creates the VM directly to exercise the deletion safeguard.
    ...    Running and stopped VMs block image deletion until the VM is removed.
    Given Image is available for VM creation
    ...    ${DIRECT_IMAGE}    ${OPENSUSE_IMAGE_URL}    storage_class=${CDI_STORAGE_CLASS}
    ${uid}=    And Get PVC Identity    ${DIRECT_IMAGE}
    And VM is created    ${DIRECT_VM}    ${DIRECT_IMAGE}    use_golden_image=${TRUE}
    And VM should be running    ${DIRECT_VM}
    And VM qemu-agent should be connected    ${DIRECT_VM}
    And VM Should Use Golden PVC    ${DIRECT_VM}    ${DIRECT_IMAGE}
    ${result}=    When Try To Delete Image    ${DIRECT_IMAGE}
    Then Image Deletion Should Be Blocked    ${result}    ${DIRECT_IMAGE}
    ...    its PVC is used by VM ${DEFAULT_NAMESPACE}/${DIRECT_VM}
    And PVC Should Be Retained    ${DIRECT_IMAGE}    ${uid}
    And DataVolume Should Be Complete    ${DIRECT_IMAGE}

    When VM is stopped    ${DIRECT_VM}
    Then VM should be stopped    ${DIRECT_VM}
    ${result}=    When Try To Delete Image    ${DIRECT_IMAGE}
    Then Image Deletion Should Be Blocked    ${result}    ${DIRECT_IMAGE}
    ...    its PVC is used by VM ${DEFAULT_NAMESPACE}/${DIRECT_VM}
    And PVC Should Be Retained    ${DIRECT_IMAGE}    ${uid}
    When VM is started    ${DIRECT_VM}
    Then VM should be running    ${DIRECT_VM}
    And VM qemu-agent should be connected    ${DIRECT_VM}

    When VM Is Deleted Keeping Volumes    ${DIRECT_VM}
    Then PVC Should Be Retained    ${DIRECT_IMAGE}    ${uid}
    When Delete CDI Image And Wait    ${DIRECT_IMAGE}
    Then Image Should Not Exist    ${DIRECT_IMAGE}

Reject Image Deletion Until Completed Clone PVC Is Removed
    [Tags]    p0    negative
    [Documentation]    A completed clone blocks image deletion even after its VM
    ...    is stopped or removed. The VM must still boot after rejected deletion.
    ...    An unrelated PVC on the same storage class must not block deletion
    ...    once the clone PVC is gone.
    Given Image is available for VM creation
    ...    ${CLONE_IMAGE}    ${OPENSUSE_IMAGE_URL}    storage_class=${CDI_STORAGE_CLASS}
    And VM is created    ${CLONE_VM}    ${CLONE_IMAGE}    boot_access_mode=ReadWriteOnce
    And VM should be running    ${CLONE_VM}
    And VM qemu-agent should be connected    ${CLONE_VM}
    And VM Should Use Only PVC    ${CLONE_VM}    ${CLONE_PVC}
    And Wait Until Keyword Succeeds    ${WAIT_TIMEOUT}    ${RETRY_INTERVAL}
    ...    CDI Clone Should Be Complete    ${CLONE_PVC}    ${CLONE_IMAGE}
    ${uid}=    And Get PVC Identity    ${CLONE_PVC}
    ${result}=    When Try To Delete Image    ${CLONE_IMAGE}
    Then Image Deletion Should Be Blocked    ${result}    ${CLONE_IMAGE}
    ...    being used by clone PVC ${DEFAULT_NAMESPACE}/${CLONE_PVC}

    When VM is stopped    ${CLONE_VM}
    Then VM should be stopped    ${CLONE_VM}
    ${result}=    When Try To Delete Image    ${CLONE_IMAGE}
    Then Image Deletion Should Be Blocked    ${result}    ${CLONE_IMAGE}
    ...    being used by clone PVC ${DEFAULT_NAMESPACE}/${CLONE_PVC}
    And PVC Should Be Retained    ${CLONE_PVC}    ${uid}
    When VM is started    ${CLONE_VM}
    Then VM should be running    ${CLONE_VM}
    And VM qemu-agent should be connected    ${CLONE_VM}

    When VM Is Deleted Keeping Volumes    ${CLONE_VM}
    Then PVC Should Be Retained    ${CLONE_PVC}    ${uid}
    ${result}=    When Try To Delete Image    ${CLONE_IMAGE}
    Then Image Deletion Should Be Blocked    ${result}    ${CLONE_IMAGE}
    ...    being used by clone PVC ${DEFAULT_NAMESPACE}/${CLONE_PVC}
    And DataVolume Should Be Complete    ${CLONE_IMAGE}

    When Create Volume    ${UNRELATED_PVC}    1Gi
    ...    storage_class=${CDI_STORAGE_CLASS}    access_mode=ReadWriteOnce
    Then Volume Is Present    ${UNRELATED_PVC}
    When Delete volume    ${CLONE_PVC}
    Then Wait Until Volume Is Deleted    ${CLONE_PVC}
    When Delete CDI Image And Wait    ${CLONE_IMAGE}
    Then Image Should Not Exist    ${CLONE_IMAGE}
    And Volume Is Present    ${UNRELATED_PVC}


*** Keywords ***
Local Suite Setup
    Skip If    '${STRATEGY}' != 'crd'    CDI deletion tests require the CRD strategy
    Skip If    $CDI_STORAGE_CLASS == '' and $CDI_STORAGE_BACKEND == 'none'
    ...    Set CDI_STORAGE_CLASS or CDI_STORAGE_BACKEND=lvm to run CDI deletion tests
    Initialize Kubernetes Client
    Prepare CDI Storage
    ${suffix}=    Generate Unique Name    cdi-delete
    Set Suite Variable    ${DIRECT_IMAGE}     direct-img-${suffix}
    Set Suite Variable    ${DIRECT_VM}        direct-vm-${suffix}
    Set Suite Variable    ${CLONE_IMAGE}      clone-img-${suffix}
    Set Suite Variable    ${CLONE_VM}         clone-vm-${suffix}
    Set Suite Variable    ${CLONE_PVC}        ${CLONE_VM}-disk-0
    Set Suite Variable    ${UNRELATED_PVC}    unrelated-${suffix}

Local Suite Teardown
    Run Keyword If Any Tests Failed    Log Variables
    Delete Suite Resources
    Cleanup CDI Storage

Delete Suite Resources
    FOR    ${vm}    IN    ${DIRECT_VM}    ${CLONE_VM}
        IF    '${vm}' != '${EMPTY}'
            Run Keyword And Ignore Error    VM Is Deleted Keeping Volumes    ${vm}
        END
    END
    FOR    ${pvc}    IN    ${CLONE_PVC}    ${UNRELATED_PVC}
        IF    '${pvc}' != '${EMPTY}'
            Run Keyword And Ignore Error    Delete volume    ${pvc}
        END
    END
    FOR    ${image}    IN    ${DIRECT_IMAGE}    ${CLONE_IMAGE}
        IF    '${image}' != '${EMPTY}'
            Run Keyword And Ignore Error    Delete CDI Image And Wait    ${image}
        END
    END
