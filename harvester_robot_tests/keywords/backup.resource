*** Settings ***
Documentation    VM Backup and Restore Keywords
Resource         variables.resource
Resource         common.resource
Resource         virtualmachine.resource
Library          ../libs/keywords/backup_keywords.py
Library          pabot.PabotLib


*** Keywords ***
Backup target is configured
    [Documentation]    Configure NFS or S3 from BACKUP_TARGET_ENDPOINT.
    ...    A nonempty BACKUP_TARGET_NFS_ENDPOINT overrides that endpoint for compatibility.
    ...    Without either endpoint, reuse the current target or skip if absent.
    ...    Serialize setup across parallel suites; run.sh cleans up after all workers.
    IF    $BACKUP_TARGET_NFS_ENDPOINT
        ${BACKUP_TARGET_ENDPOINT}=    Set Variable    ${BACKUP_TARGET_NFS_ENDPOINT}
    END
    Acquire Lock    harvester-backup-target
    TRY
        IF    $BACKUP_TARGET_ENDPOINT
            backup_keywords.configure_backup_target    ${BACKUP_TARGET_ENDPOINT}
            ...    ${BACKUP_TARGET_BUCKET_NAME}    ${BACKUP_TARGET_BUCKET_REGION}
        ELSE
            ${configured}=    backup_keywords.has_backup_target
            IF    not $configured
                Skip    No backup target configured and neither backup endpoint is set
            END
        END
        Backup target should be ready    ${BACKUP_TARGET_ENDPOINT}
    FINALLY
        Release Lock    harvester-backup-target
    END

Backup target should be ready
    [Arguments]    ${endpoint}=${EMPTY}
    [Documentation]    Wait for the target and for S3 keys to move into the Longhorn secret.
    Wait Until Keyword Succeeds    ${WAIT_TIMEOUT}    ${RETRY_INTERVAL}
    ...    backup_keywords.check_backup_target    ${endpoint}
    ...    ${BACKUP_TARGET_BUCKET_NAME}    ${BACKUP_TARGET_BUCKET_REGION}

Reset backup target after run
    [Documentation]    Run only after every suite finishes; preserve targets we did not create.
    common_keywords.init k8s api client
    backup_keywords.reset_backup_target

VM data is written for backup
    [Arguments]    ${vm_name}
    ${checksum}=    Data is written to VM    ${vm_name}    ${DATA_SIZE_MB}    pkey=${SSH_PRI_KEY}
    Set Suite Variable    ${DATA_CHECKSUM}    ${checksum}

VM data has changed since backup
    [Arguments]    ${vm_name}
    [Documentation]    Overwrite the source file so a no-op restore cannot pass.
    ${changed}=    Data is written to VM    ${vm_name}    ${DATA_SIZE_MB}    pkey=${SSH_PRI_KEY}
    Should Not Be Equal    ${changed}    ${DATA_CHECKSUM}

VM data should match the backup
    [Arguments]    ${vm_name}
    VM data should match    ${vm_name}    ${DATA_CHECKSUM}    pkey=${SSH_PRI_KEY}

VM backup is created
    [Arguments]    ${vm_name}    ${backup_name}
    [Documentation]    Create a backup of the VM
    backup_keywords.create_backup    ${vm_name}    ${backup_name}

VM backup creation should be rejected
    [Arguments]    ${vm_name}    ${backup_name}    ${error_pattern}
    [Documentation]    Creating the backup must fail with an error matching the pattern
    Run Keyword And Expect Error    ${error_pattern}
    ...    VM backup is created    ${vm_name}    ${backup_name}

Backup should be ready
    [Arguments]    ${backup_name}
    [Documentation]    Wait until the backup is ready to use
    backup_keywords.wait_for_backup_ready    ${backup_name}

VM backup is deleted
    [Arguments]    ${backup_name}
    [Documentation]    Delete a backup
    backup_keywords.delete_backup    ${backup_name}

Backup should be deleted
    [Arguments]    ${backup_name}
    [Documentation]    Wait until the backup is removed
    backup_keywords.wait_for_backup_deleted    ${backup_name}

Backup is restored to new VM
    [Arguments]    ${backup_name}    ${restore_name}    ${new_vm_name}
    [Documentation]    Restore the backup into a brand-new VM
    backup_keywords.restore_backup_to_new_vm    ${backup_name}    ${restore_name}    ${new_vm_name}

Backup is restored by replacing VM
    [Arguments]    ${backup_name}    ${restore_name}    ${delete_volumes}=${TRUE}
    [Documentation]    Restore the backup over its (stopped) source VM
    backup_keywords.restore_backup_replace_vm    ${backup_name}    ${restore_name}    ${delete_volumes}

Restore should complete
    [Arguments]    ${restore_name}
    [Documentation]    Wait until the restore reports complete
    backup_keywords.wait_for_restore_completed    ${restore_name}

Restore is deleted
    [Arguments]    ${restore_name}
    [Documentation]    Delete a restore bookkeeping object
    backup_keywords.delete_restore    ${restore_name}

Get Backup Backing Image
    [Arguments]    ${backing_image_name}
    [Documentation]    Return {state, url, checksum} of the longhorn BackupBackingImage
    ...    holding this backing image's copy on the backup target. Its url is
    ...    what Harvester puts into spec.url of an image it re-creates from
    ...    the target (sourceType restore).
    ${bbi}=    backup_keywords.get_backup_backing_image    ${backing_image_name}
    Should Not Be Empty    ${bbi}    msg=No BackupBackingImage for ${backing_image_name}
    RETURN    ${bbi}

Backup Backing Image Should Be Completed
    [Arguments]    ${backing_image_name}
    [Documentation]    Assert the backing image's copy on the backup target is
    ...    uploaded (status.state Completed)
    ${bbi}=    backup_keywords.get_backup_backing_image    ${backing_image_name}
    Should Be Equal As Strings    ${bbi.get('state', '')}    Completed
    ...    msg=BackupBackingImage of ${backing_image_name} is not Completed: ${bbi}

Wait Until Backup Backing Image Is Completed
    [Arguments]    ${backing_image_name}
    Wait Until Keyword Succeeds    ${WAIT_TIMEOUT}    ${RETRY_INTERVAL}
    ...    Backup Backing Image Should Be Completed    ${backing_image_name}

Backup volumes are recorded for cleanup
    [Arguments]    ${backup_name}
    ${volumes}=    Get Backup Volume Names    ${backup_name}
    Set Suite Variable    @{BACKUP_VOL_NAMES}    @{volumes}

Get Backup Volume Names
    [Arguments]    ${backup_name}
    [Documentation]    Return the longhorn volume names recorded in the backup.
    ...    Capture this BEFORE deleting the backup — it is the only place the
    ...    mapping to the leftover longhorn BackupVolume CRs lives.
    ${names}=    backup_keywords.get_backup_volume_names    ${backup_name}
    RETURN    ${names}

Cleanup Longhorn Backup Artifacts
    [Arguments]    ${volume_names}    ${image_name}
    [Documentation]    Delete the longhorn BackupVolume/BackupBackingImage CRs
    ...    this suite left on the backup target (longhorn then removes the
    ...    corresponding data from the store). Only CRs matching the given
    ...    volumes/image are touched, so this stays parallel-safe. Must run
    ...    while the image CR still exists.
    backup_keywords.cleanup_longhorn_backup_artifacts    ${volume_names}    ${image_name}
