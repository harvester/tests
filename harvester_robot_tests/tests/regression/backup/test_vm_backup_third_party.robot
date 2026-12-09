*** Settings ***
Documentation    Restic/Kopia VM backup and restore on LVM Block storage.
...    Run separately from pr-baseline: this suite needs an enabled S3 target,
...    its repository password, node SSH access, and exclusive LVM setup.
...    Covers both restore modes, guest SHA-256, Job credentials, and cleanup.
Test Tags        regression    backup    third-party-backup
Resource         ../../../keywords/third_party_backup.resource
Suite Setup      Local Suite Setup
Suite Teardown   Local Suite Teardown


*** Variables ***
${STRATEGY}             %{HARVESTER_OPERATION_STRATEGY=crd}
${IMAGE_NAME}           ${EMPTY}
${SSH_PUB_KEY}          ${EMPTY}
${SSH_PRI_KEY}          ${EMPTY}
${CSI_CONFIG}           ${NONE}
${CSI_CONFIG_SAVED}     ${FALSE}


*** Test Cases ***
Reject A Different Repository Password
    [Tags]    p0    negative
    backup_keywords.reject_repository_password_change

Restic Backup And Restore On LVM
    [Tags]    p0    restic
    Back Up And Restore LVM VM    restic

Kopia Backup And Restore On LVM
    [Tags]    p0    kopia
    Back Up And Restore LVM VM    kopia


*** Keywords ***
Local Suite Setup
    ${name}=    Generate Unique Name    third-party
    Set Suite Variable    ${IMAGE_NAME}    image-${name}
    Should Be Equal    ${STRATEGY}    crd
    Should Not Be Empty    ${SSH_PRIVATE_KEY}
    ...    msg=Set SSH_PRIVATE_KEY to the Harvester node RSA private key.
    Should Be Empty    ${BACKUP_TARGET_NFS_ENDPOINT}
    Set up test environment
    Backup target is configured    third_party=${TRUE}
    Prepare CDI Storage
    third_party_backup_keywords.check_lvm_storage    ${CDI_STORAGE_CLASS}
    ${previous}=    Configure LVM Snapshot Class In CSI Driver Config
    Set Suite Variable    ${CSI_CONFIG}    ${previous}
    Set Suite Variable    ${CSI_CONFIG_SAVED}    ${TRUE}
    Image is available for VM creation
    ...    ${IMAGE_NAME}    ${OPENSUSE_IMAGE_URL}    storage_class=${CDI_STORAGE_CLASS}
    ${pub}    ${pri}=    Generate SSH Keypair
    Set Suite Variable    ${SSH_PUB_KEY}    ${pub}
    Set Suite Variable    ${SSH_PRI_KEY}    ${pri}

Local Suite Teardown
    [Tags]    robot:recursive-stop-on-failure
    Run Keyword And Ignore Error    Delete image by name    ${IMAGE_NAME}
    Wait for image deleted by name    ${IMAGE_NAME}
    # Do not release storage or restore CSI settings until dependents are gone.
    Cleanup CDI Storage
    IF    $CSI_CONFIG_SAVED
        Restore LVM CSI Driver Config    ${CSI_CONFIG}
    END
