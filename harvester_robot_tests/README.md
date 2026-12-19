# Harvester Robot Framework E2E Tests

This repository contains the Harvester end-to-end tests implemented using Robot Framework, following a layered architecture pattern.

## Table of Contents

- [Overview](#overview)
- [Architecture](#architecture)
- [Requirements](#requirements)
- [Installation](#installation)
- [Kubernetes Configuration (CRD Setup)](#kubernetes-configuration-crd-setup)
- [Configuration](#configuration)
- [Running Tests](#running-tests)
- [Writing New Tests](#writing-new-tests)
- [Directory Structure](#directory-structure)
- [Troubleshooting](#troubleshooting)

## Overview

The Harvester Robot Framework test suite provides comprehensive end-to-end testing for Harvester HCI, including:

- Virtual machine lifecycle management
- Image operations (upload, download, management)
- Volume operations and storage management
- Network configuration (VLAN, cluster networks)
- Backup and restore operations
- Node management and HA scenarios
- Rancher integration testing
- Upgrade scenarios

### Implementation Strategies

This test framework supports **two implementation strategies**:

1. **CRD (Kubernetes Custom Resources)** - Default ✅
   - Uses Kubernetes APIs directly
   - Works with KubeVirt and Harvester CRDs
   - Requires direct cluster access
   
2. **REST (Harvester REST API)** - Alternative
   - Uses Harvester REST API endpoints
   - Suitable for remote testing
   - Set `HARVESTER_OPERATION_STRATEGY=rest` to use

## Architecture

The test framework follows a strict 4-layer architecture:

```
┌────────────────────────────────────────────────────────────────┐
│ Layer 1: tests/*.robot - Test Case Definition                  │
│  - Define test scenarios and workflows                         │
│  - Import Layer 2 resource files                               │
└────────────────────────────────────────────────────────────────┘
                          ↓
┌────────────────────────────────────────────────────────────────┐
│ Layer 2: keywords/*.resource - Keyword Definition              │
│  - Define reusable keywords                                    │
│  - Import Layer 3 Python keyword libraries                     │
└────────────────────────────────────────────────────────────────┘
                          ↓
┌────────────────────────────────────────────────────────────────┐
│ Layer 3: libs/keywords/*_keywords.py - Keyword Wrappers        │
│  - Create component instances                                  │
│  - Delegate to Layer 4 components                              │
│  - NO direct API calls                                         │
└────────────────────────────────────────────────────────────────┘
                          ↓
┌────────────────────────────────────────────────────────────────┐
│ Layer 4: libs/{vm,image,host,volume}/*.py - Components         │
│  - Component wrapper: delegates to CRD or REST implementation  │
│  - CRD/REST implementation: makes actual API calls             │
│  - Base: abstract base classes                                 │
└────────────────────────────────────────────────────────────────┘
```

**Important**: Each layer can ONLY call functions from the next layer or the same layer. Skip-layer dependencies are strictly forbidden.

## Requirements

### Prerequisites

1. A running Harvester cluster
2. Python 3.8 or higher
3. `kubectl` configured with access to the cluster (for CRD strategy)
4. Access to Harvester API endpoint (for REST strategy)
5. Kubernetes credentials configured in kubeconfig

### Optional Requirements

For specific test scenarios:

- **Network Tests**: VLAN configuration with proper routing and DHCP
- **Backup Tests**: a backup target. Suites use the cluster's existing
  `backup-target` setting when present, otherwise configure it from
  `BACKUP_TARGET_NFS_ENDPOINT`; they are skipped when neither is available
- **Node Management Tests**: Node power management scripts
- **Rancher Integration Tests**: External Rancher cluster

## Installation

1. Clone the repository:
```bash
git clone https://github.com/harvester/tests.git
cd harvester_robot_tests
```

2. Create a virtual environment:
```bash
python3 -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

3. Install dependencies:
```bash
pip install -r requirements.txt
```

## Kubernetes Configuration (CRD Setup)

### Default Strategy: CRD (Kubernetes Custom Resources)

The test framework uses **CRD strategy by default**. This requires Kubernetes cluster access.

### Step 1: Get Kubeconfig from Harvester Cluster

#### From Harvester UI
1. Login to Harvester Dashboard
2. Go to `Support`
3. Click `Download Kubeconfig`
4. Save the file

#### From Harvester Command Line
```bash
# SSH into a Harvester node
ssh rancher@<harvester-ip>

# Get the kubeconfig
sudo cat /etc/rancher/rke2/rke2.yaml | sed 's/127.0.0.1/<HARVESTER_IP>/g'
```

### Step 2: Set Up Kubeconfig

#### Option A: Using Default Kubeconfig Location

```bash
# The default location is $HOME/.kube/config
# Copy your cluster's kubeconfig here:

mkdir -p $HOME/.kube
cp /path/to/your/harvester-kubeconfig.yaml $HOME/.kube/config
chmod 600 $HOME/.kube/config

# Verify access:
kubectl get nodes
```

#### Option B: Using Custom Kubeconfig Location

```bash
# Export the path:
export KUBECONFIG=/path/to/your/kubeconfig.yaml

# Or set it permanently in shell profile:
echo 'export KUBECONFIG=/path/to/your/kubeconfig.yaml' >> ~/.bashrc
source ~/.bashrc
```

### Step 3: Verify Kubernetes Access

Before running tests, verify that kubectl can communicate with the cluster:

```bash
# Check nodes
kubectl get nodes
# Expected output: Should show your cluster nodes
```

### Step 4: Configure Test Strategy

#### For CRD Strategy (Default)
```bash
# Set environment variable to use CRD (default)
export HARVESTER_OPERATION_STRATEGY=crd

# Or set in .env file:
echo "HARVESTER_OPERATION_STRATEGY=crd" >> .env
```

#### For REST Strategy (Alternative)
```bash
# Set environment variable to use REST API
export HARVESTER_OPERATION_STRATEGY=rest

# Or set in .env file:
echo "HARVESTER_OPERATION_STRATEGY=rest" >> .env
```

## Configuration

### Quick Start with .env File (Recommended)

The easiest way to configure the test environment is using the `.env` file:

```bash
# 1. Copy the example configuration file
cp .env.example .env

# 2. Edit .env with your cluster details
vi .env

# 3. Update at minimum these variables:
#    HARVESTER_ENDPOINT=https://your-harvester-ip
#    HARVESTER_USERNAME=admin
#    HARVESTER_PASSWORD=your-password
#    KUBECONFIG=/path/to/your/kubeconfig  # Optional, defaults to ~/.kube/config

# 4. The run.sh script will automatically load these variables
```

### Environment Variables Reference

The `.env.example` file contains all available configuration options:

#### Required Variables (for CRD strategy):
- `KUBECONFIG` - Path to kubeconfig file (defaults to `~/.kube/config`)

#### Optional Variables:
- `HARVESTER_ENDPOINT` - Harvester API endpoint
- `HARVESTER_USERNAME` - Admin username
- `HARVESTER_PASSWORD` - Admin password
- `SSH_PRIVATE_KEY` - SSH private key (PEM) used to access the Harvester host
  node, e.g. as a jump host to reach VM guests (see `Execute Command In VM`)
- `CDI_STORAGE_CLASS` - Existing CDI-capable StorageClass (for example, LVM or Longhorn v2)
  for the [CDI image deletion tests](tests/regression/image/test_image_cdi_deletion.robot#L1).
  This suite uses the CRD strategy with `KUBECONFIG` and reuses the supplied class.
  Harvester API credentials are not needed for this suite.
  Set `OPENSUSE_IMAGE_URL` to a local image mirror when public downloads are slow.
  The direct golden PVC case reproduces the layout used by `vm-import-controller`.
  It creates the VM directly with the imported label and a reference to the
  golden PVC to verify VMImage deletion protection.
- `CDI_STORAGE_BACKEND` - Set to `lvm` to let the CDI suite prepare and clean up
  its storage using the existing LVM keywords. Requires an Active, Unprovisioned
  disk of at least 50 GiB. Defaults to `none`; the suite skips if no existing
  `CDI_STORAGE_CLASS` or backend is supplied. An existing class takes precedence.
  See [CDI storage setup](#cdi-storage-setup) for CI and local use.
- `VLAN_ID` - VLAN ID for network tests
- `VLAN_NIC` - Network interface for VLAN (default: `mgmt`)
- `BACKUP_TARGET_NFS_ENDPOINT` - NFS endpoint (`nfs://host/path`) used to
  configure the `backup-target` setting when the cluster has none yet
- `LVM_ADDON_URL` - LVM addon manifest URL; unset derives the manifest
  branch from the cluster release (see `addon/lvm/README.md`)
- `ROBOT_LOG_LEVEL` - Test log level (default: `INFO`)
- `ROBOT_OUTPUT_DIR` - Output directory for results (default: `./results`)

### Manual Configuration (Alternative)

If you prefer not to use the `.env` file, you can set environment variables manually:

```bash
# Kubernetes configuration (for CRD strategy)
export KUBECONFIG=$HOME/.kube/config
export HARVESTER_OPERATION_STRATEGY=crd

# Harvester cluster info (optional for CRD, required for REST)
export HARVESTER_ENDPOINT="https://your-harvester-ip"
export HARVESTER_USERNAME="admin"
export HARVESTER_PASSWORD="your-password"

# Test configuration
export WAIT_TIMEOUT=600
```

### Configure Test Variables

Robot Framework variables are defined in `keywords/variables.resource`. These variables:
- Use environment variables when available (via `%{VAR_NAME=default}` syntax)
- Fall back to sensible defaults if environment variables are not set
- Can be overridden at runtime using `-v` flag

## Running Tests

### Option 1: Using run.sh Script (Recommended)

The `run.sh` script automatically loads `.env` configuration and provides convenient options:

```bash
# Run all tests (with .env configuration)
./run.sh

# Run specific test file
./run.sh -f tests/regression/vm/test_vm.robot

# Run specific test suite by name
./run.sh -s test_vm

# Run a whole category (regression tests are grouped under
# vm/ volume/ image/ addon/ rancher/ subfolders)
./run.sh -s vm
./run.sh -s volume -p 6

# Run specific test case by name
./run.sh -t "Test VM Basic Lifecycle"

# Run with specific tags
./run.sh -i coretest              # Include tests tagged 'coretest'
./run.sh -i p0 -e backup          # Include p0, exclude backup tests

# Run with debug logging
./run.sh -L DEBUG

# Run with custom output directory
./run.sh -d ./my-results

# Set custom variable
./run.sh -v WAIT_TIMEOUT:1200

# Run suites in parallel with pabot (only used when -p is given)
./run.sh -p 3 -i volume           # Run volume suites across 3 processes

# Run the LVM suites in parallel; the directory prepares and cleans up its
# shared addon and volume group once by itself.
./run.sh -p 3 -f tests/regression/addon/lvm

# Run against the REST API instead of CRD
./run.sh -S rest -i volume        # Same suites, REST strategy

# Show help
./run.sh -h
```

**Parallel execution**: Passing `-p N` runs the selected suites in parallel using
[`pabot`](https://github.com/mkorpela/pabot) with `N` processes; pabot parallelizes
at the **suite (file)** level. Without `-p`, the plain `robot` runner is used as before.
Suites that run concurrently must be self-contained and clean up only their own named
resources in teardown (the volume suites follow this pattern).

Some suites need more than per-suite isolation. The LVM suites share a cluster-wide
addon and volume group, which their directory sets up and tears down exactly once
through PabotLib, under any runner. They are opt-in (excluded from broad `run.sh`
runs, CRD-only); see
[`tests/regression/addon/lvm/README.md`](tests/regression/addon/lvm/README.md).

**Operation strategy (CRD vs REST)**: The `vm`, `image`, and `volume` components pick
their implementation from the `HARVESTER_OPERATION_STRATEGY` environment variable
(`crd` by default, or `rest`). Pass `-S rest` to run the **same** suites against the
Harvester REST API instead of the Kubernetes CRD path. The variable is read when the
keyword libraries are imported, so it must be set before `robot`/`pabot` starts (the
`-S` flag handles that); a single run uses one strategy for all suites.

**PR baseline (`pr-baseline` tag)**: Those cases that should run on every PR are tagged
`pr-baseline` — most are in the VM (`vm/`), Volume (`volume/`) and Image (`image/`) suites
(lifecycle, negative, hot-plug, resize, snapshot, etc.). They are CRD-only and
parallel-safe. Heavy / hardware- or host-dependent suites are intentionally excluded:
LHv2 (`host/`, needs NVMe + the v2 data engine) and node-failure HA (`resilient/`).
Run it with:

```bash
./run.sh -i pr-baseline          # serial
./run.sh -i pr-baseline -p 8     # one process per suite, in parallel
```

To add test cases to the baseline, append `pr-baseline` to `Tags` (case level) or `Test Tags` (suite level).

The baseline includes both CDI image deletion cases; see
[CDI storage setup](#cdi-storage-setup) for their storage requirements.

**Note**: The `run.sh` script automatically:
- Loads environment variables from `.env` file if it exists
- Sets up Python path to include the libs directory
- Creates output directory if it doesn't exist
- Provides colored console output
- Shows configuration summary before running tests

### Option 2: Using Robot Command Directly

If you prefer to use the `robot` command directly:

```bash
# Run all tests
robot tests/

# Run specific test suite
robot tests/regression/vm/test_vm.robot

# Run specific test case
robot --test "Test VM Basic Lifecycle" tests/regression/vm/test_vm.robot

# Run with debug logging
robot --loglevel DEBUG tests/regression/vm/test_vm.robot

# Run with tags
robot --include smoke tests/
robot --exclude slow tests/

# Dry run (syntax validation)
robot --dryrun tests/regression/vm/test_vm.robot

# Run with custom variables
robot --variable WAIT_TIMEOUT:1200 tests/

# Generate reports in custom directory
robot --outputdir results/ tests/
```

### CDI Storage Setup

The CDI image deletion suite checks protection for both a VM using the golden PVC
directly and a completed clone PVC. Run it with an existing CDI-capable
StorageClass from `harvester_robot_tests` with the virtual environment activated:

```bash
export KUBECONFIG=/path/to/kubeconfig
export HARVESTER_OPERATION_STRATEGY=crd
export CDI_STORAGE_CLASS=lvm-cdi
./run.sh -f tests/regression/image/test_image_cdi_deletion.robot
```

For automatic LVM setup, unset `CDI_STORAGE_CLASS` and set
`CDI_STORAGE_BACKEND=lvm` before running the same command. If `run.sh` loads a
`.env`, use the same settings there. An existing class takes precedence and is
preserved by teardown.

The [CDI storage keywords](keywords/cdi_storage.resource#L1) enable the LVM addon,
label Active, Unprovisioned disks of at least 50 GiB with a generated run ID, and
create the `vg-dm-thin` volume group and a unique node-local StorageClass. Setup
waits for the CDI StorageProfile's snapshot clone strategy. Missing disks or
failed preparation fail the suite. The disks must belong to the Harvester cluster
nodes, including when those nodes are VMs hosted by a CI runner.

Teardown removes the suite's VMs, clone PVCs, and images, then waits for all PVCs
and PVs using its class to disappear before removing its labelled volume group
and StorageClass. Remaining volumes cause cleanup to fail and preserve their
storage. An initially enabled LVM addon stays enabled. This applies to both
serial Robot and suite-level Pabot runs. Run other suites with their own LVM
setup separately, since those helpers share the `vg-dm-thin` volume group name.

Harvester CI supplies `CDI_STORAGE_BACKEND=lvm` by default, and both cases run
under the `pr-baseline` tag without an `E2E-Tests-Files` override. To disable
automatic preparation, add `E2E-Tests-CDI-Storage: none` to the Harvester PR
description or select `none` for the manual workflow's `cdi_storage` input.
Local runs default to `CDI_STORAGE_BACKEND=none`; without an existing class or
an explicit backend, the suite skips.

## Test Reports

After test execution, reports are generated in the `results/` directory:

```
results/
└── YYYYMMDD_HHMMSS/
    ├── report.html         # High-level test execution summary
    ├── log.html            # Detailed execution log
    └── output.xml          # Machine-readable test results (for CI/CD)
```

## Writing New Tests

### Test File Structure

Create a new test file in the matching component subfolder under
`tests/regression/` (`vm/`, `volume/`, `image/`, `backup/`, `addon/`, `rancher/`, `host/`),
or under `tests/resilient/` for node/HA scenarios. Because suites live one level
deeper than the keyword files, resource imports use `../../../keywords/`:

```robot
*** Settings ***
Documentation    Description of your test suite
Test Tags        regression    your-category    pr-baseline

Resource         ../../../keywords/variables.resource
Resource         ../../../keywords/common.resource
Resource         ../../../keywords/virtualmachine.resource

Suite Setup       Local Suite Setup
Suite Teardown    Local Suite Teardown
Test Teardown     Common Test Teardown

*** Variables ***
${VM_NAME}    ${EMPTY}

*** Test Cases ***
Your Test Case Name
    [Tags]    p0    coretest    smoke
    [Documentation]    Detailed description of what this test does

    Given Setup preconditions
    When Perform action
    Then Verify expected result

*** Keywords ***
Local Suite Setup
    ${suffix}=    Generate Unique Name
    Set Suite Variable    ${VM_NAME}    vm-${suffix}
    Set up test environment

Local Suite Teardown
    # Parallel-safe: only delete THIS suite's own named resources. Never use the
    # global `Cleanup test resources` here -- under pabot it would delete other
    # suites' live resources (anything labelled harvesterhci.io/test).
    Run Keyword If All Tests Passed    Delete Suite Resources
    Run Keyword If Any Tests Failed    Log Variables

Delete Suite Resources
    Run Keyword And Ignore Error    VM is deleted    ${VM_NAME}
```

### Test Steps (BDD Style)

Write the steps of a test case in the behavior-driven style, as in the example
above. Robot Framework ignores the prefixes when it resolves a keyword, they only
make the test report readable as precondition, action and expected result:

- `Given`: the precondition, e.g. `Given VM should be running    ${VM_NAME}`
- `When`: the action under test, e.g. `When Snapshot is created    ${VM_NAME}    ${SNAPSHOT_NAME}`
- `Then`: the expected result, e.g. `Then Snapshot should be ready    ${SNAPSHOT_NAME}`
- `And`: a further step of the same kind as the one before

A test that only has a `Then` step, or none of these prefixes at all, is usually
missing its precondition or action.

### Adding New Keywords

> [!IMPORTANT]
> A `.robot` suite file should only define its local suite setup and teardown
> keywords (`Local Suite Setup`, `Local Suite Teardown` and the
> `Delete Suite Resources` helper of the teardown). Place all other keywords in
> a `keywords/*.resource` file.

1. Define keywords in `keywords/*.resource`:
```robot
*** Keywords ***
My Custom Keyword
    [Arguments]    ${arg1}    ${arg2}
    Log    Doing something with ${arg1} and ${arg2}
    my_python_keyword    ${arg1}    ${arg2}
```

2. Implement in `libs/keywords/*_keywords.py`:
```python
class MyKeywords:
    def __init__(self):
        self.component = MyComponent()
    
    def my_python_keyword(self, arg1, arg2):
        return self.component.do_something(arg1, arg2)
```

### Test Tags

Use appropriate tags for your tests:

- **Priority**: `p0` (critical), `p1` (high), `p2` (medium)
- **Category**: `coretest`, `regression`, `negative`, `sanity`, `smoke`
- **Component**: `virtualmachines`, `images`, `volumes`, `storage`, `networks`, `backup`, `ha`
- **Special**:
  * `pr-baseline` (CRD-only, parallel-safe cases run on every PR)
  * `experimental`
  * `known-issue`

> Tip: tests are also grouped on disk by component subfolder
> (`tests/regression/vm`, `volume`, `image`, `backup`, `addon`, `rancher`, `host`), so you can
> run a whole category with `./run.sh -s vm` without relying on tags.

### Best Practices

1. **Layer Discipline**: Never skip layers when calling functions
2. **Test Independence**: Each test should be self-contained
3. **Descriptive Names**: Use clear, descriptive names
4. **Documentation**: Document test purpose, steps, and expected results
5. **Cleanup**: Always clean up resources in teardown
6. **Unique Names**: Use generated unique names to avoid conflicts
7. **Proper Tagging**: Tag tests appropriately for selective execution
8. **Assertions**: Use explicit assertions to verify expected behavior
9. **Logging**: Use logging for debugging and understanding test flow
10. **Timeout Handling**: Always set appropriate timeouts for async operations

## Directory Structure

```
harvester_robot_tests/
├── README.md                        # This file
├── requirements.txt                 # Python dependencies
├── run.sh                           # Test runner script
├── Dockerfile
├── .env.example                     # Example environment file
├── keywords/                        # Layer 2: Resource files
│   ├── variables.resource
│   ├── common.resource
│   ├── virtualmachine.resource
│   ├── image.resource
│   ├── volume.resource
│   ├── network.resource
│   └── ...
├── libs/                            # Layers 3 & 4: Python implementation
│   ├── keywords/                    # Layer 3: Keyword wrappers
│   │   ├── vm_keywords.py
│   │   ├── image_keywords.py
│   │   └── ...
│   ├── vm/                          # Layer 4: VM component
│   │   ├── vm.py                    # Component wrapper
│   │   ├── crd.py                   # CRD implementation ✨
│   │   ├── rest.py                  # REST implementation
│   │   └── base.py
│   ├── image/
│   ├── utility/
│   └── ...
├── scripts/
│   └── node-management/
└── tests/                           # Layer 1: Test cases
    ├── regression/                  # grouped by component into subfolders
    │   ├── __init__.robot           # applies the `regression` tag to the whole tree
    │   ├── vm/                      # VM lifecycle, negative, volumes, hot-plug
    │   ├── volume/                  # PVC CRUD, negative, from-image, resize, snapshot
    │   ├── image/                   # image tests grouped by different sources, negative
    │   ├── backup/                  # VM backup and restore (needs backup-target)
    │   ├── addon/                   # addon + NVIDIA toolkit
    │   ├── rancher/                 # Rancher integration
    │   └── host/                    # host-dependent (LHv2 / NVMe data engine)
    └── resilient/                   # node-failure / HA scenarios
```

## Troubleshooting

### Kubeconfig Issues

**Error: `Unable to connect to cluster`**

```bash
# Verify kubeconfig path
echo $KUBECONFIG

# Set correct kubeconfig
export KUBECONFIG=$HOME/.kube/config

# Verify access
kubectl get nodes
```

**Error: `No kubeconfig found`**

```bash
# Check if kubeconfig exists
ls -la $HOME/.kube/config

# If not, get from Harvester:
# 1. Via Harvester UI: Cluster > Local > Kubeconfig
# 2. Or SSH to node and get it
```

### CRD Strategy Issues

**Error: `connection refused` when using CRD**

```bash
# Verify you have direct cluster access
kubectl cluster-info

# Verify KubeVirt CRDs exist
kubectl get crd | grep kubevirt

# Check Kubernetes version (should be 1.18+)
kubectl version
```

**Error: `Permission denied` creating VMs**

```bash
# Verify RBAC permissions
kubectl auth can-i create virtualmachines --namespace=default

# Check service account
kubectl get serviceaccount -n default
```

### Tests Fail to Connect to Harvester

- Verify `HARVESTER_ENDPOINT` is correct (for REST strategy)
- Check credentials are valid
- Ensure network connectivity from test machine to cluster
- Verify firewall rules allow access to API endpoint

### Image Download Timeouts

- Increase `WAIT_TIMEOUT` variable
- Use `image_cache_url` to serve images from local cache
- Check network bandwidth and firewall rules

## Contributing

When contributing new tests:

1. Follow the 4-layer architecture strictly
2. Add appropriate documentation and tags
3. Ensure tests clean up all resources
4. Test locally before submitting
5. Update this README if adding new features
6. For CRD strategy, test with `kubectl` access
7. For REST strategy, test with API credentials
