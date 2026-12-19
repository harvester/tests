*** Settings ***
Documentation    Every side menu item opens its page.
...    One test per menu item, so a broken page fails on its own; menu groups match v1.9.
...    UI-only: `./run.sh -S gui`.
Test Tags        dashboard    navigation    ui    ui-only

Resource    ../../../keywords/variables.resource
Resource    ../../../keywords/common.resource
Resource    ../../../keywords/dashboard.resource

Suite Setup       Set up test environment
Suite Teardown    Tear down test environment
Test Teardown     Common Test Teardown


*** Test Cases ***
Test Navigate To Dashboard
    Given Harvester home page is opened
    When User opens menu item    Dashboard
    Then Menu item page should be shown    Cluster: local

Test Navigate To Hosts
    Given Harvester home page is opened
    When User opens menu item    Hosts
    Then Menu item page should be shown    Hosts

Test Navigate To Virtual Machines
    Given Harvester home page is opened
    When User opens menu item    Virtual Machines
    Then Menu item page should be shown    Virtual Machines

Test Navigate To Volumes
    Given Harvester home page is opened
    When User opens menu item    Volumes
    Then Menu item page should be shown    Volumes

Test Navigate To Images
    Given Harvester home page is opened
    When User opens menu item    Images
    Then Menu item page should be shown    Images

Test Navigate To Namespaces
    Given Harvester home page is opened
    When User opens menu item    Namespaces
    Then Menu item page should be shown    Namespaces

Test Navigate To Cluster Network Configuration
    Given Harvester home page is opened
    When User opens menu item    Cluster Network Configuration    Networks
    Then Menu item page should be shown    Cluster Network Configuration

Test Navigate To Virtual Machine Networks
    Given Harvester home page is opened
    When User opens menu item    Virtual Machine Networks    Networks
    Then Menu item page should be shown    Virtual Machine Networks

Test Navigate To Virtual Machine Schedules
    Given Harvester home page is opened
    When User opens menu item    Virtual Machine Schedules    Backup and Snapshots
    Then Menu item page should be shown    Virtual Machine Schedules

Test Navigate To Virtual Machine Backups
    Given Harvester home page is opened
    When User opens menu item    Virtual Machine Backups    Backup and Snapshots
    Then Menu item page should be shown    Virtual Machine Backups

Test Navigate To Virtual Machine Snapshots
    Given Harvester home page is opened
    When User opens menu item    Virtual Machine Snapshots    Backup and Snapshots
    Then Menu item page should be shown    Virtual Machine Snapshots

Test Navigate To Volume Snapshots
    Given Harvester home page is opened
    When User opens menu item    Volume Snapshots    Backup and Snapshots
    Then Menu item page should be shown    Volume Snapshots

Test Navigate To Alertmanager Configurations
    Given Harvester home page is opened
    When User opens menu item    Alertmanager Configurations    Monitoring & Logging    Monitoring
    Then Menu item page should be shown    Alertmanager Configurations

Test Navigate To Cluster Flows
    Given Harvester home page is opened
    When User opens menu item    Cluster Flows    Monitoring & Logging    Logging
    Then Menu item page should be shown    Cluster Flows

Test Navigate To Cluster Outputs
    Given Harvester home page is opened
    When User opens menu item    Cluster Outputs    Monitoring & Logging    Logging
    Then Menu item page should be shown    Cluster Outputs

Test Navigate To Flows
    Given Harvester home page is opened
    When User opens menu item    Flows    Monitoring & Logging    Logging
    Then Menu item page should be shown    Flows

Test Navigate To Outputs
    Given Harvester home page is opened
    When User opens menu item    Outputs    Monitoring & Logging    Logging
    Then Menu item page should be shown    Outputs

Test Navigate To Templates
    Given Harvester home page is opened
    When User opens menu item    Templates    Advanced
    Then Menu item page should be shown    Templates

Test Navigate To SSH Keys
    Given Harvester home page is opened
    When User opens menu item    SSH Keys    Advanced
    Then Menu item page should be shown    SSH Keys

Test Navigate To Cloud Configuration Templates
    Given Harvester home page is opened
    When User opens menu item    Cloud Configuration Templates    Advanced
    Then Menu item page should be shown    Cloud Configuration Templates

Test Navigate To Storage Classes
    Given Harvester home page is opened
    When User opens menu item    Storage Classes    Advanced
    Then Menu item page should be shown    Storage Classes

Test Navigate To PCI Devices
    Given Harvester home page is opened
    When User opens menu item    PCI Devices    Advanced
    Then Menu item page should be shown    PCI Devices

Test Navigate To Add-ons
    Given Harvester home page is opened
    When User opens menu item    Add-ons    Advanced
    Then Menu item page should be shown    Add-ons

Test Navigate To Secrets
    Given Harvester home page is opened
    When User opens menu item    Secrets    Advanced
    Then Menu item page should be shown    Secrets

Test Navigate To Settings
    Given Harvester home page is opened
    When User opens menu item    Settings    Advanced
    Then Menu item page should be shown    Settings

Test Product Logo
    [Documentation]    The top-left logo is the Harvester (or SUSE Virtualization) logo
    Given Harvester home page is opened
    Then Product logo should match    (harvester|suse-virtualization).*\\.svg
