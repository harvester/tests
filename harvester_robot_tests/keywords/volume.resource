*** Settings ***
Documentation    Volume Keywords
Resource         variables.resource
Resource         common.resource
Library          ../libs/keywords/volume_keywords.py

*** Keywords ***
# size
Get Volume Size
    [Arguments]    ${vol_name}
    ${status}=    volume_keywords.get_volume_status    ${vol_name}
    RETURN    ${status["capacity"]["storage"]}

Volume Size Is ${size_gi}Gi
    [Arguments]    ${vol_name}
    ${actual_size}=    Get Volume Size    ${vol_name}
    Should Be Equal As Strings    ${actual_size}    ${size_gi}Gi

Update Volume Size to ${new_size}Gi
    [Arguments]    ${vol_name}
    volume_keywords.expand_volume    ${vol_name}    ${new_size}Gi

# status
Volume Phase Is ${phase}
    [Arguments]    ${vol_name}
    ${status}=    volume_keywords.get_volume_status    ${vol_name}
    Should Be Equal As Strings    ${status["phase"]}    ${phase}

Volume State Is Ready/In-use
    [Arguments]    ${vol_name}
    ${blocking}=    volume_keywords.get_volume_blocking_conditions    ${vol_name}
    Should Be Empty    ${blocking}

Wait Until Volume Is Active
    [Arguments]    ${vol_name}
    Sleep    ${SLEEP_TIMEOUT}s    reason=Buffer time for volume changes
    Wait Until Keyword Succeeds    ${WAIT_TIMEOUT}    ${RETRY_INTERVAL}
        ...    Volume Phase Is Bound    ${vol_name}
    Wait Until Keyword Succeeds    ${WAIT_TIMEOUT}    ${RETRY_INTERVAL}
        ...    Volume State Is Ready/In-use    ${vol_name}

Wait Until VM Boot Volume Is Healthy
    [Arguments]    ${vm_name}
    [Documentation]    Wait until the Longhorn volume backing a VM's boot disk
    ...    reaches robustness=healthy (all replicas in RW mode).
    ...
    ...    A VM's boot PVC is always named <vm-name>-disk-0.
    ${pvc_name}=    Set Variable    ${vm_name}-disk-0
    volume_keywords.wait_for_longhorn_volume_healthy    ${pvc_name}

Volume Is Active
    [Arguments]    ${vol_name}
    Volume Phase Is Bound    ${vol_name}
    Volume State Is Ready/In-use    ${vol_name}

# lifecycle
A ${size_gi}Gi Volume is Created
    [Arguments]    ${vol_name}
    Create ${size_gi}Gi Volume    ${vol_name}
    Wait Until Volume Is Active    ${vol_name}
    Volume Size Is ${size_gi}Gi    ${vol_name}

Create Volume
    [Arguments]    ${vol_name}    ${size}=${DEFAULT_VOLUME_SIZE}    ${storage_class}=${DEFAULT_STORAGE_CLASS}    ${replicas}=${DEFAULT_VM_REPLICAS}    ${volume_mode}=Block    ${access_mode}=ReadWriteMany
    [Documentation]    Create a volume (PVC) backed by the given storage class.
    ...    access_mode defaults to ReadWriteMany, which is what Harvester uses for VM
    ...    volumes. Pass ReadWriteOnce to produce a volume that makes any VM attaching
    ...    it non-live-migratable.
    volume_keywords.create_volume    ${vol_name}    ${size}    ${replicas}    blockdev
    ...    storage_class=${storage_class}    volume_mode=${volume_mode}    access_mode=${access_mode}

Create ${size_gi}Gi Volume
    [Arguments]    ${vol_name}
    Create Volume    ${vol_name}    ${size_gi}Gi

Create Volumes Concurrently
    [Arguments]    ${vol_names}    ${size}=10Gi
    [Documentation]    Create the given volumes in parallel and wait for each to bind.
    ...    Returns a list of {name, success, error} result dicts.
    ${results}=    volume_keywords.create_volumes_concurrently    ${vol_names}    ${size}
    RETURN    ${results}

Delete Volumes Concurrently
    [Arguments]    ${vol_names}
    [Documentation]    Delete the given volumes in parallel and wait for each to be gone.
    ...    Returns a list of {name, success, error} result dicts.
    ${results}=    volume_keywords.delete_volumes_concurrently    ${vol_names}
    RETURN    ${results}

All Volume Operations Should Succeed
    [Arguments]    ${results}
    [Documentation]    Assert every concurrent volume operation result succeeded
    FOR    ${r}    IN    @{results}
        Should Be True    ${r}[success]    msg=Volume ${r}[name] failed: ${r}[error]
    END

Create Volume From Image
    [Arguments]    ${vol_name}    ${image_name}    ${size}=${None}
    [Documentation]    Create a volume (PVC) backed by a VM image. Size defaults to the
    ...    image's virtual size (rounded up to whole GiB) when not given.
    volume_keywords.create_volume_from_image    ${vol_name}    ${image_name}    ${size}

Volume Image Id Should Be
    [Arguments]    ${vol_name}    ${expected_image_id}
    [Documentation]    Assert the volume's harvesterhci.io/imageId annotation matches
    ${image_id}=    volume_keywords.get_volume_image_id    ${vol_name}
    Should Be Equal As Strings    ${image_id}    ${expected_image_id}
    ...    msg=Expected volume ${vol_name} to be backed by ${expected_image_id}, got '${image_id}'

Delete Volume
    [Arguments]    ${vol_name}
    volume_keywords.delete_volume    ${vol_name}

Wait Until Volume Is Deleted
    [Arguments]    ${vol_name}
    volume_keywords.wait_for_volume_deleted    ${vol_name}

# negative
Try To Create Volume
    [Arguments]    ${vol_name}    ${size}    ${replicas}=${DEFAULT_VM_REPLICAS}
    [Documentation]    Attempt to create a volume that is expected to be rejected.
    ...    Returns a result dict {success, code, message}; never fails on rejection.
    ${result}=    volume_keywords.try_create_volume    ${vol_name}    ${size}    ${replicas}
    RETURN    ${result}

Volume Should Not Exist
    [Arguments]    ${vol_name}
    [Documentation]    Assert the volume is absent (e.g. after a rejected creation)
    ${exists}=    volume_keywords.volume_exists    ${vol_name}
    Should Not Be True    ${exists}
    ...    msg=Volume ${vol_name} should not exist after a failed creation

Try To Get Volume
    [Arguments]    ${vol_name}
    [Documentation]    Attempt to get a volume expected to be missing.
    ...    Returns a result dict {success, code, message}; never fails on 404.
    ${result}=    volume_keywords.try_get_volume    ${vol_name}
    RETURN    ${result}

Try To Delete Volume
    [Arguments]    ${vol_name}
    [Documentation]    Attempt to delete a volume expected to be missing.
    ...    Returns a result dict {success, code, message}; never fails on 404.
    ${result}=    volume_keywords.try_delete_volume    ${vol_name}
    RETURN    ${result}

Try To Resize Volume
    [Arguments]    ${vol_name}    ${new_size}
    [Documentation]    Attempt to resize a volume (e.g. a shrink expected to be rejected).
    ...    Returns a result dict {success, code, message}; never fails on rejection.
    ${result}=    volume_keywords.try_expand_volume    ${vol_name}    ${new_size}
    RETURN    ${result}

Export Volume To Image
    [Arguments]    ${vol_name}    ${image_name}    ${target_storage_class}=${DEFAULT_STORAGE_CLASS}
    ...    ${backend}=${EMPTY}
    [Documentation]    Start exporting a volume to a VM image (sourceType=export-from-volume).
    ...    The export runs asynchronously; the source volume is in use while it proceeds.
    ...    backend=cdi exports into a CDI golden image PVC (Longhorn V2, LVM, third-party storage).
    volume_keywords.export_volume_to_image    ${vol_name}    ${image_name}    ${target_storage_class}
    ...    ${backend}

Get Longhorn Volume Of
    [Arguments]    ${pvc_name}
    [Documentation]    Return the Longhorn Volume CR backing a bound PVC.
    ${lh_volume}=    volume_keywords.get_longhorn_volume    ${pvc_name}
    Should Not Be Equal    ${lh_volume}    ${NONE}    msg=No Longhorn volume backs PVC ${pvc_name}
    RETURN    ${lh_volume}

Volume ${pvc_name} Should Be A Linked Clone Of ${source_pvc_name}
    [Documentation]    Assert that the Longhorn volume of a PVC is a completed linked clone of
    ...    the Longhorn volume of the source PVC.
    ${clone}=    Get Longhorn Volume Of    ${pvc_name}
    ${source}=    Get Longhorn Volume Of    ${source_pvc_name}
    Should Be Equal    ${clone}[spec][cloneMode]    linked-clone
    ...    msg=Volume ${pvc_name} was not created as a linked clone
    Should Be Equal    ${clone}[spec][dataSource]    vol://${source}[metadata][name]
    ...    msg=Volume ${pvc_name} is not cloned from ${source_pvc_name}
    ${state}=    Evaluate    ($clone.get('status') or {}).get('cloneStatus', {}).get('state', '')
    Should Be Equal    ${state}    completed    msg=Clone of ${pvc_name} is not completed

Wait Until Volume ${pvc_name} Is A Linked Clone Of ${source_pvc_name}
    [Documentation]    A PVC is Bound before Longhorn finishes the clone (longhorn/longhorn#14599),
    ...    so wait for the clone to complete before asserting it.
    Wait Until Keyword Succeeds    ${WAIT_TIMEOUT}    ${RETRY_INTERVAL}
    ...    Volume ${pvc_name} Should Be A Linked Clone Of ${source_pvc_name}

Volume ${pvc_name} Should Allocate Less Than ${source_pvc_name}
    [Documentation]    Assert that a linked clone stores less data than its source, which it
    ...    shares instead of copying.
    ${clone}=    Get Longhorn Volume Of    ${pvc_name}
    ${source}=    Get Longhorn Volume Of    ${source_pvc_name}
    ${clone_bytes}=    Evaluate    int($clone['status'].get('actualSize', 0))
    ${source_bytes}=    Evaluate    int($source['status'].get('actualSize', 0))
    Should Be True    ${source_bytes} > 0    msg=Source volume ${source_pvc_name} reports no data
    Should Be True    ${clone_bytes} < ${source_bytes}
    ...    msg=Linked clone ${pvc_name} allocates ${clone_bytes} bytes, source ${source_bytes} bytes

Longhorn Volume Should Not Exist
    [Arguments]    ${lh_volume_name}
    ${lh_volume}=    volume_keywords.get_longhorn_volume_by_name    ${lh_volume_name}
    Should Be Equal    ${lh_volume}    ${NONE}    msg=Longhorn volume ${lh_volume_name} still exists

Wait Until Longhorn Volume Is Deleted
    [Arguments]    ${lh_volume_name}
    Wait Until Keyword Succeeds    ${WAIT_TIMEOUT}    ${RETRY_INTERVAL}
    ...    Longhorn Volume Should Not Exist    ${lh_volume_name}

Volume Is Present
    [Arguments]    ${vol_name}
    ${status}=    volume_keywords.get_volume_status    ${vol_name}
    Should Not Be Empty    ${status}

Volume Should Be Listed
    [Arguments]    ${vol_name}
    ${volumes}=    volume_keywords.list_volumes
    ${names}=    Evaluate    [v['metadata']['name'] for v in $volumes]
    Should Contain    ${names}    ${vol_name}

# snapshot
Create Volume Snapshot
    [Arguments]    ${vol_name}    ${snapshot_name}    ${snapshot_class}=longhorn-snapshot
    volume_keywords.create_volume_snapshot    ${vol_name}    ${snapshot_name}    ${snapshot_class}

Wait Until Snapshot Is Ready
    [Arguments]    ${snapshot_name}
    volume_keywords.wait_for_snapshot_ready    ${snapshot_name}

Delete Volume Snapshot
    [Arguments]    ${vol_name}    ${snapshot_name}
    volume_keywords.delete_volume_snapshot    ${vol_name}    ${snapshot_name}

Clone Volume From Volume
    [Arguments]    ${source_vol_name}    ${new_vol_name}    ${storage_class}=${DEFAULT_STORAGE_CLASS}    ${volume_mode}=Block    ${access_mode}=ReadWriteMany    ${size}=${EMPTY}
    volume_keywords.clone_volume_from_volume
    ...    ${source_vol_name}
    ...    ${new_vol_name}
    ...    storage_class=${storage_class}
    ...    volume_mode=${volume_mode}
    ...    access_mode=${access_mode}
    ...    size=${size}

Restore Volume From Snapshot
    [Arguments]    ${vol_name}    ${snapshot_name}    ${new_vol_name}    ${storage_class}=${DEFAULT_STORAGE_CLASS}    ${volume_mode}=Block    ${access_mode}=ReadWriteMany    ${size}=${EMPTY}
    volume_keywords.restore_volume_from_snapshot
    ...    ${vol_name}
    ...    ${snapshot_name}
    ...    ${new_vol_name}
    ...    storage_class=${storage_class}
    ...    volume_mode=${volume_mode}
    ...    access_mode=${access_mode}
    ...    size=${size}
