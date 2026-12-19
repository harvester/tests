*** Settings ***
Documentation    VM Backup and Restore Test Cases
...    Port of harvester/tests test_4_vm_backup_restore.py TestBackupRestore
...    basic flow: backup a VM, restore it into a new VM, restore it over the
...    original VM, then delete the backup.
...    Write guest data before backup and verify its SHA-256 after both restores.
...    Suite Setup ensures the cluster backup-target setting is configured:
...    BACKUP_TARGET_ENDPOINT configures NFS or S3; S3 also needs bucket,
...    region, and credentials. Without an endpoint, reuse an existing target
...    or skip if absent. Parallel suites share setup; run.sh resets a target
...    it created only after all suites finish. CI owns MinIO's lifecycle.
Test Tags        backup    virtualmachines    pr-baseline

Resource    ../../../keywords/variables.resource
Resource    ../../../keywords/common.resource
Resource    ../../../keywords/image.resource
Resource    ../../../keywords/virtualmachine.resource
Resource    ../../../keywords/backup.resource

Suite Setup       Local Suite Setup
Suite Teardown    Local Suite Teardown


*** Variables ***
# Dynamic Variables
${IMG_NAME}                ${EMPTY}
${VM_NAME}                 ${EMPTY}
${BACKUP_NAME}             ${EMPTY}
${RESTORED_VM_NAME}        ${EMPTY}
${RESTORE_NEW_NAME}        ${EMPTY}
${RESTORE_REPLACE_NAME}    ${EMPTY}
${SSH_PRI_KEY}             ${EMPTY}
${DATA_CHECKSUM}           ${EMPTY}
${DATA_SIZE_MB}            16
# Longhorn volume names recorded from the backup before it is deleted, so the
# teardown can clean the leftover BackupVolume CRs on the backup target.
@{BACKUP_VOL_NAMES}


*** Test Cases ***
Create VM Backup
    [Tags]    p0
    [Documentation]    Back up the running VM and wait until the backup is ready to use
    Given VM should be running    ${VM_NAME}
    ${checksum}=    Data is written to VM    ${VM_NAME}    ${DATA_SIZE_MB}    pkey=${SSH_PRI_KEY}
    Set Suite Variable    ${DATA_CHECKSUM}    ${checksum}
    When VM backup is created    ${VM_NAME}    ${BACKUP_NAME}
    Then Backup should be ready    ${BACKUP_NAME}

Restore Backup To New VM
    [Tags]    p0
    [Documentation]    Restore to a new VM and verify its data matches the backup.
    Given Backup should be ready    ${BACKUP_NAME}
    When Backup is restored to new VM    ${BACKUP_NAME}    ${RESTORE_NEW_NAME}    ${RESTORED_VM_NAME}
    Then Restore should complete    ${RESTORE_NEW_NAME}
    And VM should be running    ${RESTORED_VM_NAME}
    And VM data should match    ${RESTORED_VM_NAME}    ${DATA_CHECKSUM}    pkey=${SSH_PRI_KEY}

Restore Backup To Replace Original VM
    [Tags]    p0
    [Documentation]    Stop the original VM, restore the backup over it with the
    ...    previous volumes deleted, and verify the backup's data is restored.
    Given Backup should be ready    ${BACKUP_NAME}
    ${changed}=    Data is written to VM    ${VM_NAME}    ${DATA_SIZE_MB}    pkey=${SSH_PRI_KEY}
    Should Not Be Equal    ${changed}    ${DATA_CHECKSUM}
    And VM is stopped    ${VM_NAME}
    And VM should be stopped    ${VM_NAME}
    When Backup is restored by replacing VM    ${BACKUP_NAME}    ${RESTORE_REPLACE_NAME}
    Then Restore should complete    ${RESTORE_REPLACE_NAME}
    And VM should be running    ${VM_NAME}
    And VM data should match    ${VM_NAME}    ${DATA_CHECKSUM}    pkey=${SSH_PRI_KEY}

Delete VM Backup
    [Tags]    p0
    [Documentation]    Delete the backup and verify it is removed
    ${vol_names}=    Get Backup Volume Names    ${BACKUP_NAME}
    Set Suite Variable    @{BACKUP_VOL_NAMES}    @{vol_names}
    When VM backup is deleted    ${BACKUP_NAME}
    Then Backup should be deleted    ${BACKUP_NAME}


*** Keywords ***
Local Suite Setup
    # Set the resource names BEFORE anything that can fail or skip: the suite
    # teardown always runs, and cleaning up with still-empty names would poll
    # collection URLs for minutes (and an empty-name delete targets the whole
    # collection).
    ${suffix}=    Generate Unique Name
    Set Suite Variable    ${IMG_NAME}                img-${suffix}
    Set Suite Variable    ${VM_NAME}                 vm-bak-${suffix}
    Set Suite Variable    ${BACKUP_NAME}             backup-${suffix}
    Set Suite Variable    ${RESTORED_VM_NAME}        vm-restored-${suffix}
    Set Suite Variable    ${RESTORE_NEW_NAME}        restore-new-${suffix}
    Set Suite Variable    ${RESTORE_REPLACE_NAME}    restore-replace-${suffix}
    Should Not Be Empty    ${SSH_PRIVATE_KEY}
    ...    msg=Set SSH_PRIVATE_KEY to the RSA private key for the Harvester nodes.
    Set up test environment
    Backup target is configured
    Image is available for VM creation    ${IMG_NAME}    ${OPENSUSE_IMAGE_URL}
    ${pub}    ${pri}=    Generate SSH Keypair
    Set Suite Variable    ${SSH_PRI_KEY}    ${pri}
    VM is created    ${VM_NAME}    ${IMG_NAME}    ssh_public_key=${pub}
    VM should be running    ${VM_NAME}

Local Suite Teardown
    # Parallel-safe: only delete this suite's own named resources.
    # Keep the failure state for debugging by cleaning up only when all tests pass.
    Run Keyword If All Tests Passed    Delete Suite Resources
    Run Keyword If Any Tests Failed    Log    Keeping suite resources for debugging.

Delete Suite Resources
    # Backup first (it references the source VM), then restores, VMs, image.
    Run Keyword And Ignore Error    VM backup is deleted    ${BACKUP_NAME}
    Run Keyword And Ignore Error    Restore is deleted    ${RESTORE_NEW_NAME}
    Run Keyword And Ignore Error    Restore is deleted    ${RESTORE_REPLACE_NAME}
    Run Keyword And Ignore Error    VM is deleted    ${RESTORED_VM_NAME}
    Run Keyword And Ignore Error    VM is deleted    ${VM_NAME}
    # Longhorn keeps BackupVolume/BackupBackingImage bookkeeping CRs (and the
    # matching data on the backup target) even after the VMBackup is deleted.
    # Clean ours before the image goes away — the backing image lookup needs
    # the live image CR.
    Run Keyword And Ignore Error    Cleanup Longhorn Backup Artifacts    ${BACKUP_VOL_NAMES}    ${IMG_NAME}
    Run Keyword And Ignore Error    Delete image by name    ${IMG_NAME}
