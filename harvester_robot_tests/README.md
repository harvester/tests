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
- **Backup Tests**: set `BACKUP_TARGET_ENDPOINT` to configure an NFS or
  S3-compatible backup target. S3 also needs the bucket, region, and credentials
  described below. The legacy `BACKUP_TARGET_NFS_ENDPOINT` overrides the generic
  endpoint when nonempty. Without either endpoint, suites reuse the cluster's
  current target or skip when it has none. An explicit target that cannot be
  configured fails the tests.
  The basic backup/restore suite also requires `SSH_PRIVATE_KEY` with the RSA
  private key for the Harvester nodes (`rancher` user), and SSH access from the
  runner to those nodes. It generates a separate guest keypair for cloud-init.
  The existing SSH helper enables forwarding on the nodes when needed.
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
  The direct golden-PVC case reproduces VM importer output using its imported label
  and a direct PVC reference; it does not run an external VM import.
- `CDI_STORAGE_BACKEND` - Set to `lvm` to let the CDI suite prepare and clean up
  its storage using the existing LVM keywords. Requires an Active, Unprovisioned
  disk of at least 50 GiB. Defaults to `none`; the suite skips if no existing
  `CDI_STORAGE_CLASS` or backend is supplied. An existing class takes precedence.
  See [CDI storage setup](tests/regression/image/README.md#L1) for CI and local use.
- `VLAN_ID` - VLAN ID for network tests
- `VLAN_NIC` - Network interface for VLAN (default: `mgmt`)
- `BACKUP_TARGET_ENDPOINT` - Target for Robot to configure: `nfs://host:/export`
  for NFS, or `http://host:port` / `https://host` for S3-compatible storage.
  When both endpoint variables are unset, reuse the existing target or skip.
- `BACKUP_TARGET_NFS_ENDPOINT` - Supported legacy alias for NFS configurations.
  A nonempty value overrides `BACKUP_TARGET_ENDPOINT` at the start of backup
  setup, including when supplied through Robot's `-v` option. Both names use
  the same configuration and readiness checks. Leave this alias unset or empty
  when using the generic endpoint for S3.
- `BACKUP_TARGET_BUCKET_NAME`, `BACKUP_TARGET_BUCKET_REGION` - Required for S3
- `BACKUP_TARGET_ACCESS_KEY_ID`, `BACKUP_TARGET_SECRET_ACCESS_KEY` - Required to
  configure S3. Python reads these directly from the environment, keeping them
  out of Robot variables and keyword arguments. NFS ignores the S3 fields.
- `LVM_ADDON_URL` - LVM addon manifest URL; unset derives the manifest
  branch from the cluster release (see `addon/lvm/README.md`)
- `ROBOT_LOG_LEVEL` - Test log level (default: `INFO`)
- `ROBOT_OUTPUT_DIR` - Output directory for results (default: `./results`)

#### Harvester CI MinIO target

Harvester's E2E workflow starts a temporary MinIO server, creates a bucket,
and passes the endpoint, bucket name, region, and generated credentials in
`.env`. CI does not touch the Harvester Setting CR. Both
[VM backup/restore](tests/regression/backup/test_vm_backup.robot) and
[custom backing image](tests/regression/backup/test_vm_backup_custom_backing_image.robot)
suites call [Backup target is configured](keywords/backup.resource#L10), which
configures the target and waits for its `configured` condition and for Harvester
to move S3 credentials into its Longhorn secret.

The basic VM backup/restore suite carries `pr-baseline`, which Harvester's E2E
workflow selects for PRs and pushes to release branches. The custom backing
image suite is temporarily excluded because Longhorn's data-source credential
parser can panic on comma-separated `NO_PROXY` values
([longhorn/longhorn#14689](https://github.com/longhorn/longhorn/issues/14689)).
It remains available through explicit suite selection or its other tags.
To run only the basic backup/restore suite, using the target variables above:

```bash
./run.sh -S crd -f tests/regression/backup/test_vm_backup.robot
```

The basic suite writes 16 MiB of random data to the guest boot disk, runs `sync`,
and saves its SHA-256 before backup. Both new-VM and replacement restores must
read back the same checksum. Before replacement, it overwrites the source file
and confirms the checksum changed, so retaining the old disk cannot pass.
This verifies the test file's contents, rather than every byte of every volume.

Setup holds a PabotLib lock across configuration and readiness checks, so
parallel suites share one target without repeating updates. An existing target
with the same type, endpoint, bucket, region, and addressing style is reused.
A different existing target fails setup: clear it explicitly before running
against a new target, since its stripped S3 credentials cannot be restored.

[run.sh](run.sh) records ownership in a private temporary file shared by its
workers and runs [target cleanup](tasks/backup_cleanup.robot) after all workers
finish, including after failures. It resets only a target this run created;
pre-existing targets and targets changed by someone else are preserved. Cleanup
failure makes the run fail without hiding an earlier test failure. Direct
`robot`/`pabot` invocations also configure targets, but leave them for reuse;
use `run.sh` or `docker-run.sh` for automatic setting cleanup.

CI always removes MinIO, its data, and generated credential files. If a failed
test leaves a backup in progress and Harvester rejects resetting the setting,
cleanup reports the error and CI still removes MinIO. The next CI job restores
the cluster from its golden image. `.env` files are excluded from Docker builds.

The setup behavior can be checked without a cluster from `harvester_robot_tests/`:

```bash
./venv/bin/python -m unittest discover -s tests/unit -p 'test_backup*.py' -v
```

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

The baseline includes both CDI image deletion cases. They require an existing
`CDI_STORAGE_CLASS` or `CDI_STORAGE_BACKEND=lvm`; automatic LVM setup needs an
Active, Unprovisioned disk of at least 50 GiB. Harvester CI supplies the LVM
backend by default.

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

## Restic/Kopia backup and restore on LVM

The [third-party backup suite](tests/regression/backup/test_vm_backup_third_party.robot)
is Phase 1 of [VM backup E2E coverage](https://github.com/harvester/harvester/issues/10567).
It requires the controller, webhook and CRDs from Harvester
[#12013](https://github.com/harvester/harvester/pull/12013) and
[#12383](https://github.com/harvester/harvester/pull/12383), including restore volume sizes.
The shared setup comes from tests [#3092](https://github.com/harvester/tests/pull/3092)
and the CDI/LVM helpers in [#3040](https://github.com/harvester/tests/pull/3040).

For each engine it backs up a running LVM Block VM, restores to a new VM,
then changes the original data and restores over the original VM. Both restores
must match the original guest SHA-256. It also checks password-change admission,
Job/Secret namespace and ownership, secretKeyRef credentials, disabled API tokens,
restore progress, exact destination PV binding, reclaim-policy restoration, and
cleanup of tracked temporary resources. This phase does not inject crashes or
exercise the 30-minute stale-lock recovery path.

Run it **separately** from other backup or LVM suites. It is deliberately outside
`pr-baseline` and excluded from broad `run.sh` selections; Harvester CI invokes
it after baseline and before explicitly requested extra suites. Do not use
Pabot test-level splitting: the suite owns shared storage and repository setup.

Use the existing S3 and node SSH environment described above. Additionally:

```bash
export CDI_STORAGE_BACKEND=lvm
read -rsp 'Repository password: ' BACKUP_TARGET_REPOSITORY_PASSWORD
export BACKUP_TARGET_REPOSITORY_PASSWORD
printf '\n'
./run.sh -S crd -W \
  -f tests/regression/backup/test_vm_backup_third_party.robot \
  -d /tmp/harvester-third-party-backup
```

Supply both AWS credentials even when reusing a target: the admission test
resubmits them without exposing them as Robot arguments. A pre-existing target
must already be the matching S3 target with third-party backups enabled; the
suite refuses to enable or replace someone else's target. An empty target is
configured using the repository password from the environment and is reset by
`run.sh` after the suite. Saved Setting credentials must be masked before testing.

Set `CDI_STORAGE_CLASS` to reuse an existing LVM class with Block support and
`reclaimPolicy: Delete`, or leave it empty to provision LVM using the existing
CDI helper (an Active, Unprovisioned disk of at least 50 GiB is required).
The suite restores its CSI snapshot-class registration and removes only storage
it created, after its VMs, image, PVCs and PVs are gone. If cleanup fails, storage
is retained rather than deprovisioning a volume still in use.

Local unit and dry-run checks do not validate a live backup. CI/lab reports must
be checked before this development coverage is considered validated.
