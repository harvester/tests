*** Settings ***
Documentation    Shared Restic/Kopia workflow using the existing backup and guest-data helpers.
Resource         backup.resource
Resource         cdi_storage.resource
Library          ../libs/keywords/third_party_backup_keywords.py


*** Keywords ***
Back Up And Restore LVM VM
    [Arguments]    ${engine}
    ${name}=    Generate Unique Name    ${engine}
    TRY
        VM is created    ${name}    ${IMAGE_NAME}    ssh_public_key=${SSH_PUB_KEY}
        ...    boot_access_mode=ReadWriteOnce
        VM should be running    ${name}
        ${checksum}=    Data is written to VM    ${name}    16    pkey=${SSH_PRI_KEY}
        VM backup is created    ${name}    backup-${name}    ${engine}
        Third Party Jobs Should Use Secrets    backup-${name}    VirtualMachineBackup    ${engine}
        Backup should be ready    backup-${name}
        third_party_backup_keywords.check_backup_volumes    backup-${name}    ${engine}    ${CDI_STORAGE_CLASS}
        Third Party Workloads Should Be Removed    backup-${name}    VirtualMachineBackup

        Backup is restored to new VM    backup-${name}    new-${name}    restored-${name}
        Verify Third Party Restore    new-${name}    restored-${name}    ${engine}    ${checksum}

        ${changed}=    Data is written to VM    ${name}    16    pkey=${SSH_PRI_KEY}
        Should Not Be Equal    ${changed}    ${checksum}
        VM is stopped    ${name}
        VM should be stopped    ${name}
        Backup is restored by replacing VM    backup-${name}    replace-${name}
        Verify Third Party Restore    replace-${name}    ${name}    ${engine}    ${checksum}

        ${uid}=    third_party_backup_keywords.get_parent_uid    backup-${name}    VirtualMachineBackup
        VM backup is deleted    backup-${name}
        Backup should be deleted    backup-${name}    ${WAIT_TIMEOUT}
        Wait Until Keyword Succeeds    ${WAIT_TIMEOUT}    ${RETRY_INTERVAL}
        ...    third_party_backup_keywords.check_workload_cleanup    ${uid}
    FINALLY
        Cleanup Third Party Case    ${name}
    END

Verify Third Party Restore
    [Arguments]    ${restore}    ${vm}    ${engine}    ${checksum}
    Third Party Jobs Should Use Secrets    ${restore}    VirtualMachineRestore    ${engine}
    Restore should complete    ${restore}
    third_party_backup_keywords.check_restore_volumes    ${restore}    ${CDI_STORAGE_CLASS}
    VM should be running    ${vm}
    VM data should match    ${vm}    ${checksum}    pkey=${SSH_PRI_KEY}
    Third Party Workloads Should Be Removed    ${restore}    VirtualMachineRestore

Third Party Jobs Should Use Secrets
    [Arguments]    ${name}    ${kind}    ${engine}
    Wait Until Keyword Succeeds    ${WAIT_TIMEOUT}    1s
    ...    third_party_backup_keywords.check_job_credentials    ${name}    ${kind}    ${engine}

Third Party Workloads Should Be Removed
    [Arguments]    ${name}    ${kind}
    ${uid}=    third_party_backup_keywords.get_parent_uid    ${name}    ${kind}
    Wait Until Keyword Succeeds    ${WAIT_TIMEOUT}    ${RETRY_INTERVAL}
    ...    third_party_backup_keywords.check_workload_cleanup    ${uid}

Cleanup Third Party Case
    [Tags]    robot:recursive-stop-on-failure
    [Arguments]    ${name}
    # The restore webhook requires its target VM to be deleted first.
    FOR    ${vm}    IN    restored-${name}    ${name}
        VM is deleted    ${vm}
        VM should be deleted    ${vm}
    END
    FOR    ${restore}    IN    new-${name}    replace-${name}
        Restore is deleted    ${restore}
        Wait Until Keyword Succeeds    ${WAIT_TIMEOUT}    ${RETRY_INTERVAL}
        ...    third_party_backup_keywords.check_restore_deleted    ${restore}
    END
    VM backup is deleted    backup-${name}
    Backup should be deleted    backup-${name}    ${WAIT_TIMEOUT}
