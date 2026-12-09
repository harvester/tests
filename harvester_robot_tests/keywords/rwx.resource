*** Settings ***
Documentation    Host-side CSI simulation and guest NFS resilience.
Resource         common.resource
Library          ../libs/keywords/rwx_keywords.py

*** Keywords ***
Initialize RWX Suite
    ${processes}=    Get Variable Value    ${PABOTNUMBEROFPROCESSES}    1
    Should Be Equal As Integers    ${processes}    1    RWX requires a serial run
    Set Up Test Environment
    ${name}=    Generate Unique Name    rwx
    rwx_keywords.initialize_rwx    ${name}    ${OUTPUT DIR}

Prepare RWX Network
    rwx_keywords.prepare_rwx_network

Reserve RWX Address
    rwx_keywords.reserve_rwx_address

Create RWX Volume
    rwx_keywords.create_rwx_volume

Enable RWX Volume
    rwx_keywords.enable_rwx_volume

Mount RWX Volume In Guest
    rwx_keywords.create_rwx_guest    ${OPENSUSE_IMAGE_URL}

Replace Share Manager
    rwx_keywords.replace_share_manager

Verify RWX Recovery
    rwx_keywords.verify_rwx_recovery

Collect RWX Diagnostics
    rwx_keywords.collect_rwx_diagnostics

Cleanup RWX Suite
    rwx_keywords.cleanup_rwx
