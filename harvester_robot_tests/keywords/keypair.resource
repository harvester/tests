*** Settings ***
Documentation    SSH Key (harvesterhci.io KeyPair) Keywords.
...    User actions ("is created/cloned/deleted") and checks ("should ...")
...    run through HARVESTER_OPERATION_STRATEGY (crd, rest or gui): under gui
...    the test acts and verifies in the browser. Setup ("exists") and
...    cleanup always use the API.
Library    ../libs/keywords/keypair_keywords.py

Resource    variables.resource
Resource    common.resource


*** Keywords ***
# ---- setup / cleanup (API) ----
SSH key exists
    [Arguments]    ${name}    ${public_key}    ${namespace}=${DEFAULT_NAMESPACE}
    [Documentation]    Given-step: create a validated SSH key through the API
    keypair_keywords.create keypair via api    ${name}    ${public_key}    ${namespace}    ${WAIT_TIMEOUT}

Delete SSH key if it exists
    [Arguments]    ${name}    ${namespace}=${DEFAULT_NAMESPACE}
    [Documentation]    Idempotent API delete for suite teardowns
    ${exists}=    keypair_keywords.keypair exists via api    ${name}    ${namespace}
    IF    ${exists}
        keypair_keywords.delete keypair via api    ${name}    ${namespace}    ${WAIT_TIMEOUT}
    END

# ---- user actions (selected strategy) ----
SSH key is created
    [Arguments]    ${name}    ${public_key}    ${namespace}=${DEFAULT_NAMESPACE}
    keypair_keywords.create keypair    ${name}    ${public_key}    ${namespace}

SSH key is cloned
    [Arguments]    ${source_name}    ${name}    ${namespace}=${DEFAULT_NAMESPACE}
    [Documentation]    UI: row action Clone on the source key
    keypair_keywords.clone keypair    ${source_name}    ${name}    ${namespace}

SSH key is deleted
    [Arguments]    ${name}    ${namespace}=${DEFAULT_NAMESPACE}
    [Documentation]    UI: row action Delete and confirm the prompt
    keypair_keywords.delete keypair    ${name}    ${namespace}

# ---- checks (selected strategy) ----
SSH key should be validated
    [Arguments]    ${name}    ${namespace}=${DEFAULT_NAMESPACE}    ${timeout}=${WAIT_TIMEOUT}
    keypair_keywords.wait for keypair validated    ${name}    ${namespace}    ${timeout}

SSH key public key should be
    [Arguments]    ${name}    ${expected_public_key}    ${namespace}=${DEFAULT_NAMESPACE}
    ${actual}=    keypair_keywords.get keypair public key    ${name}    ${namespace}
    Should Be Equal As Strings    ${actual.strip()}    ${expected_public_key.strip()}
    ...    msg=SSH key ${namespace}/${name} has an unexpected public key

SSH key should be deleted
    [Arguments]    ${name}    ${namespace}=${DEFAULT_NAMESPACE}    ${timeout}=${WAIT_TIMEOUT}
    keypair_keywords.wait for keypair deleted    ${name}    ${namespace}    ${timeout}
