# Table Of Contents

- [Overview](#overview)
- [Backend Tests](#backend)
    - [Robot Framework Tests](#robot)
    - [Pytest Tests](#pytest)
    - [Prerequisites (pytest)](#prerequisites)
    - [Configure Options in config.yml](#configure_options)
        - [Deprecated Config Options](#deprecated_config)
        - [Minimal Config Options](#minimal_config)
        - [Image Config Options](#image_config)
        - [Network Config Options](#network_config)
        - [Backup Config Options](#backup_config)
        - [Host Config Options](#host_config)
        - [Terraform Config Options](#terraform_config)
        - [Rancher Integration Config Options](#rancher_config)
    - [Run Tests (pytest)](#run_tests)
    - [Contribute](#contribute)
        - [Add New Tests](#add_new_test)


# Overview <a name="overview" />
This repository contains the Harvester backend tests (Robot Framework and pytest). You can look into the part that you are interested in.



# Backend Tests <a name="backend"/>
Backend tests are written in two frameworks:
- **Robot Framework** (`harvester_robot_tests/`) - the target framework. **Any new test case must be added here**, and every robot test case must have a `[Documentation]` (no test skeletons). See [harvester_robot_tests/README.md](harvester_robot_tests/README.md) for setup, configuration, running and writing tests.
- **pytest** (`harvester_e2e_tests/`) - legacy. Still run and maintained while tests are migrated to Robot suite by suite.

## Robot Framework Tests <a name="robot" />
At a glance (details in the [robot README](harvester_robot_tests/README.md)):
- 4-layer architecture: `tests/*.robot` -> `keywords/*.resource` -> `libs/keywords/*_keywords.py` -> `libs/<component>/*.py`. Layers must not be skipped.
- Runs against a Harvester cluster via CRD (default) or REST (`HARVESTER_OPERATION_STRATEGY`); configured by `.env`, not `config.yml`.
- Run with `./run.sh` from `harvester_robot_tests/`, e.g. `./run.sh -i pr-baseline`.

## Pytest Tests <a name="pytest" />
The pytest end-to-end tests rely on Harvester's API calls. Test cases are placed under `harvester_e2e_tests` with the following convention:
   1. `apis/` - Fundamental test cases which only relying on Harvester cluster and its API.
   1. `integrations/` - General test cases relying on external resource accessibility.  Most test cases are placed in here and need several configuration options inputted by `config.yml`
   1. `scenarios/` - Test cases to fit specific scenarios.

When a pytest case is ported to Robot, add the `@pytest.mark.robot_ported` mark to it.

## Prerequisites (pytest) <a name="prerequisites" />
- Existing Harvester cluster
- Python3, version >= `3.6`
- tox (optional)

The (e2e) tests are expected to be ran against a given Harvester cluster. In addition, the tests are executed via [tox][tox] so make sure it is installed, either via [Python pip][pip] or vendor package manager.


## Configure Options in config.yml <a name="configure_options" />
The section explains the configure options the **pytest** test cases depend on. `config.yml` is only applicable to pytest.
Notice that configuration options in [config.yml](config.yml) can be overwritten by command line parameters.
For example, to overwrite the `endpoint` option, we can use the `--endpoint` parameter while running the tests.

### Deprecated Config Options <a name="deprecated_config" />
- `do-not-cleanup`
- `harvester_cluster_nodes`
- `backup-scripts-location`

### Minimal Config Options <a name="minimal_config" />
- `endpoint` for Harvester API endpoint
- `username` for Harvester Dashboard username, it is fixed as `admin`
- `password` for Harvester Dashboard password
- `wait_timeout` Waiting time (seconds) for any test steps need to wait state change or polling

### Image Config Options <a name="image_config" />
- `image-cache-url`
- `win-image-url`

While running the tests, the image fixtures will attempt to create the test images by providing the download URLs for the various cloud image providers (e.g. `https://download.opensuse.org/repositories/Cloud:/Images:/Leap_15.3/images/openSUSE-Leap-15.3.x86_64-NoCloud.qcow2`). Sometimes a given cloud image provider URL can be slow or inaccessible, which cause the underlying tests to fail. Therefore, it is recommended to create a local web server to cache the images that the tests depended on. We can then use the `--image-cache-url` parameter to convey the image cache URL to the tests. The absence of the `--image-cache-url` parameter means the tests will attempt to directly download the images directly from the cloud image providers instead.

### Network Config Options <a name="network_config" />
- `vlan-id`, be used to create **VM Network**, should be integer and in range 1 to 4094
- `vlan-nic`, be used to create **Cluster Network Config**, the NIC should be available in all nodes.

Some tests required VLAN networking. Those tests are disabled unless a VLAN ID and VLAN interface (NIC) are specified. For those tests to be successful, the VLAN routing and DHCP must be properly setup prior to running the tests. Setting up VLAN networking is infrastructure-specific, and therefore outside the scope of this document. Please work with your IT infrastructure team create the appropriate VLANs.

When using the virtual Harvester cluster (i.e. [vagrant-pxe-harvester](https://github.com/harvester/ipxe-examples)), the VLAN ID must be `1`, and the VLAN NIC must be `harvester-mgmt`.

### Backup Config Options <a name="backup_config" />
To test NFS related test cases, following Options is required:
- `nfs-endpoint`
- `nfs-mount-dir`

To test S3 related test cases, following Options is required:
- `region`
- `accessKeyId`
- `secretAccessKey`
- `bucketName`

### Host Config Options <a name="host_config" />
- `node-scripts-location`
    - most contains: `power_on.sh`, `power_off.sh`, `reboot.sh`

Some tests required manipulating the hosts where the VMs are running in order to
test scheduling resiliency and disaster recovery scenarios. Therefore, we need
external scripts to power-on, power-off, and to reboot a given Harvester node. The
host management scripts are expected to be provided by users out-of-band for the following reasons:

1. the scripts are specific to the Harvester environment. For example,
   for a virtual vagrant environment, the scripts may simply just performing
   `vagrant halt <node name>` and `vagrant up <node name>`. However for a
   baremetal environment managed by IPMI, the scripts may need to
   use IPMI CLI.
2. for certain environments (i.e. IPMI, RedFish, etc), credential is required.

The host management scripts must all be placed into the same directory and must
be named `power_on.sh`, `power_off.sh`, and `reboot.sh`. All the scripts must
accept exactly two parameters, which are host name and host IP. Please see the
[scripts/vagrant](scripts/vagrant) directory for examples.

Host management tests must be invoked with the `host_management` marker, along with the `--node-scripts-location` parameter which points to the directory that contains the host management shell scripts.

### Terraform Config Options <a name="terraform_config" />

The Harvester [terraform][terraform] test requires [terraform][terraform] CLI. Please refer to [terraform][terraform] on how to download and install the CLI.

### Rancher Integration Config Options <a name="rancher_config" />
- `rancher-endpoint`
- `rancher-admin-password`
- `rancher-cluster-wait-timeout`
- `kubernetes-version`

Optionally, in order to run the Rancher integration tests, an external Rancher cluster is also required. The Rancher integration tests are disabled unless the Rancher (API) endpoint is specified.



## Run Tests (pytest) <a name="run_tests" />
Prior to running the (e2e) tests, you must edit [config.yml](config.yml) to provide the correct configuration.

You can execute tests via [tox][tox] or python command; to execute without tox, you will need to install dependencies first. (via `pip install -r test-requirements.txt`, we will recommend to use **virtual environment** for it)

Executing the tests via tox or python have a bit of difference as follows:
```bash
# execute by tox, you can use `-e py36` for executing with python3.6
tox -e py38 -- harvester_e2e_tests
# execute by python
python -m pytest harvester_e2e_tests
# in a virtual environment, you can even use `pytest` directly:
pytest harvester_e2e_tests
```

Some examples for executing dynamically:
```bash
# To generate report into html
pytest harvester_e2e_tests --html=test_result.html

# To list all tests
pytest harvester_e2e_tests --collect-only
# To list all markers
pytest harvester_e2e_tests --markers
# To list all markers for test topics
pytest harvester_e2e_tests --markers | grep related
# To list all markers for test priority
pytest harvester_e2e_tests --markers | grep priority

# To list filtered tests by marks
pytest harvester_e2e_tests --collect-only -m "hosts and p0 or images and p0"
# equals to
pytest harvester_e2e_tests --collect-only -m "p0 and (hosts or images)"
```

You can check pytest's [documentation](https://docs.pytest.org/en/latest/usage.html) for advanced usage.



## Contribute <a name="contribute" />
New tests go to Robot Framework. The guidelines below only apply to maintaining existing pytest tests.

### Test Fixture <a name="add_new_fixture"/>
- Shareable fixture
    - Scope must be `session` or `module`
    - Able to be tear down gracefully
    - Be placed in `fixtures/<topic_file>.py`
- Specific fixture
    - Be placed in test file

### Add New Tests <a name="add_new_test" />

Here are the general guidelines for changing a pytest e2e test:
- File name should starts with `test_`
- Add Markers for new Test
    - Priority markers: `p0`, `p1` and `p2`
    - At least add 1 topic marker
- Any constants should be unique or inputted by configuration
- Any delay (sleep) should have explicit reason
- Make sure tear down is safe for other tests
- Tests should be using [fixtures][pytest fixtures] as much as possible as the [fixtures][pytest fixtures] should be able to clean up after themselves upon exit. Otherwise, the test must clean up whatever artifacts it creates upon exit.
    - All [fixtures][pytest fixtures] must be able to cleanup itself using the [recommended yield technique](https://docs.pytest.org/en/6.2.x/fixture.html#yield-fixtures-recommended)
- If the test requires new configurations, make sure to add them to both [config.yml](config.yml) and [harvester_e2e_tests/conftest.py](harvester_e2e_tests/conftest.py). [config.yml](config.yml) should have the default values.
    - If the sharable fixture requires configuration options, we should always check inputted value is valid or fail the fixture.



[tox]: https://tox.readthedocs.io/en/latest/
[pip]: https://pip.pypa.io/en/stable/
[flake8]: https://flake8.pycqa.org/en/latest/
[pytest]: https://docs.pytest.org/en/6.2.x/
[pytest fixtures]: https://docs.pytest.org/en/6.2.x/fixture.html#fixture
[pytest markers]: https://docs.pytest.org/en/6.2.x/example/markers.html
[terraform]: https://www.terraform.io/
[AWS S3]: https://aws.amazon.com/s3/


# Build `requirements.txt` for Robot or `test-requirements.txt` for base tests:
- `pip3 install pip-tools==7.5.3` locally
- `pip-compile --generate-hashes test-requirements.in -o test-requirements.txt`
- same for lint requirements like `pip-compile --generate-hashes lint-requirements.in -o lint-requirements.txt` so flake8 is happy
