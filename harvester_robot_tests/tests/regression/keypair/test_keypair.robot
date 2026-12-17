*** Settings ***
Documentation    SSH Key (KeyPair) lifecycle: create, clone and delete.
...    Port of harvester-ui-tests (Cypress) testcases/VM settings/ssh-keys.spec.ts.
...    Strategy-agnostic: `./run.sh -S gui` performs and checks the
...    steps in the UI (Given-setup and cleanup use the API), crd/rest use the API only.
Test Tags        keypair    ui

Resource    ../../../keywords/variables.resource
Resource    ../../../keywords/common.resource
Resource    ../../../keywords/keypair.resource

Suite Setup       Local Suite Setup
Suite Teardown    Local Suite Teardown
Test Teardown     Common Test Teardown


*** Variables ***
# Dynamic Variables
${PUBLIC_KEY}         ${EMPTY}
${KEY_NAME}           ${EMPTY}
${SOURCE_KEY_NAME}    ${EMPTY}
${CLONE_KEY_NAME}     ${EMPTY}
${DELETE_KEY_NAME}    ${EMPTY}


*** Test Cases ***
Create SSH Key
    [Tags]    p0    smoke
    [Documentation]    Create an SSH key; Harvester must validate it and keep the public key
    When SSH key is created    ${KEY_NAME}    ${PUBLIC_KEY}
    Then SSH key should be validated    ${KEY_NAME}
    And SSH key public key should be    ${KEY_NAME}    ${PUBLIC_KEY}

Clone SSH Key
    [Tags]    p1
    [Documentation]    Cloning an SSH key creates a new validated key with the same public key
    Given SSH key exists    ${SOURCE_KEY_NAME}    ${PUBLIC_KEY}
    When SSH key is cloned    ${SOURCE_KEY_NAME}    ${CLONE_KEY_NAME}
    Then SSH key should be validated    ${CLONE_KEY_NAME}
    And SSH key public key should be    ${CLONE_KEY_NAME}    ${PUBLIC_KEY}

Delete SSH Key
    [Tags]    p0
    [Documentation]    A deleted SSH key disappears
    Given SSH key exists    ${DELETE_KEY_NAME}    ${PUBLIC_KEY}
    When SSH key is deleted    ${DELETE_KEY_NAME}
    Then SSH key should be deleted    ${DELETE_KEY_NAME}


*** Keywords ***
Local Suite Setup
    ${suffix}=    Generate Unique Name
    Set Suite Variable    ${KEY_NAME}           ssh-${suffix}
    Set Suite Variable    ${SOURCE_KEY_NAME}    ssh-src-${suffix}
    Set Suite Variable    ${CLONE_KEY_NAME}     ssh-clone-${suffix}
    Set Suite Variable    ${DELETE_KEY_NAME}    ssh-del-${suffix}
    ${public_key}    ${_}=    Generate SSH Keypair
    Set Suite Variable    ${PUBLIC_KEY}    ${public_key}
    Set up test environment

Local Suite Teardown
    # Parallel-safe: only delete this suite's own named resources.
    Run Keyword If All Tests Passed    Delete Suite Resources
    Run Keyword If Any Tests Failed    Log Variables
    Tear down test environment

Delete Suite Resources
    FOR    ${name}    IN    ${KEY_NAME}    ${SOURCE_KEY_NAME}    ${CLONE_KEY_NAME}    ${DELETE_KEY_NAME}
        Run Keyword And Ignore Error    Delete SSH key if it exists    ${name}
    END
