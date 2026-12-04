*** Settings ***
Documentation    VM Storage Migration Test Cases
...    harvester/harvester#12531: cancelling an online storage migration must
...    clear the VMI migration state, so the VM can be migrated again.
Test Tags        virtualmachines    storage-migration

Resource    ../../../keywords/variables.resource
Resource    ../../../keywords/common.resource
Resource    ../../../keywords/host.resource
Resource    ../../../keywords/image.resource
Resource    ../../../keywords/volume.resource
Resource    ../../../keywords/virtualmachine.resource

Suite Setup       Local Suite Setup
Suite Teardown    Local Suite Teardown
Test Teardown     Common Test Teardown


*** Variables ***
${MIGRATION_STATE_ANNOTATION}    harvesterhci.io/migrationState
${MIGRATION_UID_ANNOTATION}      harvesterhci.io/migrationUID
# Dynamic Variables
${IMG_NAME}         ${EMPTY}
${VM_NAME}          ${EMPTY}
${DATA_VOLUME}      ${EMPTY}
${TARGET_VOLUME}    ${EMPTY}


*** Test Cases ***
Abort After Cancelling A Storage Migration Clears The VM Migration State
    [Tags]    p1    negative
    [Documentation]    Start a storage migration to a target volume that can never bind,
    ...    so the migration stays Pending/Scheduling. Cancel it: the pending
    ...    migration keeps running, and the only migration action offered is
    ...    Abort Migration. Abort it (this deletes the VirtualMachineInstanceMigration)
    ...    and verify that the VMI migration annotations are removed and that the
    ...    VM offers Migrate again instead of Abort Migration.
    ...    Issue: https://github.com/harvester/harvester/issues/12531
    VM should eventually offer action    ${VM_NAME}    migrate
    VM storage migration is started    ${VM_NAME}    ${DATA_VOLUME}    ${TARGET_VOLUME}
    VM migration should reach phase    ${VM_NAME}    Pending    Scheduling    Scheduled
    VMI annotation should be one of    ${VM_NAME}    ${MIGRATION_STATE_ANNOTATION}
    ...    Pending migration    Migrating
    VM should eventually offer action    ${VM_NAME}    cancelStorageMigration

    VM storage migration is cancelled    ${VM_NAME}
    # Abort only after KubeVirt processed the cancel, as a user does after the page
    # refreshes. The pending migration is still there and is the one being aborted.
    VM storage migration should be cancelled    ${VM_NAME}
    VM migration should reach phase    ${VM_NAME}    Pending    Scheduling    Scheduled
    VM should eventually offer action    ${VM_NAME}    abortMigration
    VM migration is aborted    ${VM_NAME}

    VMI annotation should be absent    ${VM_NAME}    ${MIGRATION_STATE_ANNOTATION}
    VMI annotation should be absent    ${VM_NAME}    ${MIGRATION_UID_ANNOTATION}
    VM should eventually offer action    ${VM_NAME}    migrate
    VM should not offer action    ${VM_NAME}    abortMigration
    VM should be running    ${VM_NAME}


Orphaned VMI Migration State Is Reset
    [Tags]    p1
    [Documentation]    When the migration that the VMI migration annotations point at no
    ...    longer exists (for example, the last update of a deleted migration was
    ...    lost), Harvester must reset the annotations so the VM can be migrated again.
    ...    Issue: https://github.com/harvester/harvester/issues/12531
    VMI has an orphaned migration state    ${VM_NAME}
    VMI annotation should be absent    ${VM_NAME}    ${MIGRATION_STATE_ANNOTATION}
    VMI annotation should be absent    ${VM_NAME}    ${MIGRATION_UID_ANNOTATION}
    VM should eventually offer action    ${VM_NAME}    migrate
    VM should not offer action    ${VM_NAME}    abortMigration


*** Keywords ***
Local Suite Setup
    Set up test environment
    ${node_count}=    Get cluster node count
    Skip If    ${node_count} < 2    Storage migration needs at least 2 nodes
    ${suffix}=    Generate Unique Name
    Set Suite Variable    ${IMG_NAME}         img-${suffix}
    Set Suite Variable    ${VM_NAME}          vm-${suffix}
    Set Suite Variable    ${TARGET_VOLUME}    target-${suffix}
    Image is available for VM creation    ${IMG_NAME}    ${OPENSUSE_IMAGE_URL}
    VM is created with extra disks    ${VM_NAME}    ${IMG_NAME}    1Gi
    VM should be running    ${VM_NAME}
    ${volumes}=    Get VM Volumes    ${VM_NAME}
    Set Suite Variable    ${DATA_VOLUME}    ${volumes}[-1]
    Create Unbindable Volume    ${TARGET_VOLUME}    1Gi

Local Suite Teardown
    # Parallel-safe: only delete this suite's own named resources.
    Run Keyword If All Tests Passed    Delete Suite Resources
    Run Keyword If Any Tests Failed    Log Variables

Delete Suite Resources
    Run Keyword And Ignore Error    VM storage migration is cancelled    ${VM_NAME}
    Run Keyword And Ignore Error    VM is deleted    ${VM_NAME}
    Run Keyword And Ignore Error    Delete Volume    ${TARGET_VOLUME}
    Run Keyword And Ignore Error    Delete image by name    ${IMG_NAME}
