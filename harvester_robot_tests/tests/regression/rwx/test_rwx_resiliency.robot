*** Settings ***
Documentation    Simulate CSI create/publish on Harvester and verify a guest's
...              original NFS mount survives a Share Manager RWX IP change.
...              Requires an unused RWX network on a disposable cluster.
Test Tags        regression    rwx-resiliency    pr-baseline
Resource         ../../../keywords/rwx.resource
Suite Setup      Local Suite Setup
Suite Teardown   Local Suite Teardown

*** Test Cases ***
Guest NFS Mount Survives Share Manager IP Change
    Prepare RWX Network
    Reserve RWX Address
    Create RWX Volume
    Enable RWX Volume
    Mount RWX Volume In Guest
    Replace Share Manager
    Verify RWX Recovery

*** Keywords ***
Local Suite Setup
    Initialize RWX Suite

Local Suite Teardown
    Run Keyword And Continue On Failure    Collect RWX Diagnostics
    Cleanup RWX Suite
