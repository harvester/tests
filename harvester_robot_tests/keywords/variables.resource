*** Settings ***
Documentation    Global Variables for Harvester Robot Tests
Library          Collections
Library          String
Library          DateTime

*** Variables ***
# Harvester Cluster
${HARVESTER_ENDPOINT}           %{HARVESTER_ENDPOINT=https://localhost}
${HARVESTER_USERNAME}           %{HARVESTER_USERNAME=admin}
${HARVESTER_PASSWORD}           %{HARVESTER_PASSWORD=password}

# SSH private key (PEM) used to access the Harvester host node
${SSH_PRIVATE_KEY}              %{SSH_PRIVATE_KEY=}

# Timeouts and Intervals
${WAIT_TIMEOUT}                 %{WAIT_TIMEOUT=600}
${RETRY_INTERVAL}               3
${SLEEP_TIMEOUT}                3

# Images
${OPENSUSE_IMAGE_URL}           %{OPENSUSE_IMAGE_URL=https://cdn.opensuse.org/distribution/leap/16.1/appliances/Leap-16.1-Minimal-VM.x86_64-Cloud.qcow2}
${OPENSUSE_SSH_USER}            opensuse
${UBUNTU_IMAGE_URL}             %{UBUNTU_IMAGE_URL=https://cloud-images.ubuntu.com/releases/24.04/release/ubuntu-24.04-server-cloudimg-amd64.img}
${UBUNTU_SSH_USER}              ubuntu

# Network
${VLAN_ID}                      %{VLAN_ID=2011}
${VLAN_NIC}                     %{VLAN_NIC=eno50}

# VM Defaults
${DEFAULT_VM_CPU}               2
${DEFAULT_VM_MEMORY}            4Gi
${DEFAULT_VM_REPLICAS}          3

# Storage
${DEFAULT_STORAGE_CLASS}        harvester-longhorn
${DEFAULT_VOLUME_SIZE}          10Gi
${RWX_HOST_STORAGE_CLASS}       %{RWX_HOST_STORAGE_CLASS=longhorn-rwx}

# Test Execution
${LOOP_COUNT}                   3
${RETRY_COUNT}                  100

# Namespaces and Labels
${DEFAULT_NAMESPACE}            default
${KUBE_SYSTEM_NAMESPACE}        kube-system
${LONGHORN_NAMESPACE}           longhorn-system
${LABEL_TEST}                   test-harvester

# PabotLib lock for suites that provision unprovisioned NVMe disks (LHv2). Held from
# suite setup to teardown, so that parallel suites never pick the same free disk.
${LHV2_DISK_LOCK}               lhv2-disks

# Backup
# NFS endpoint (nfs://host/path) used to configure the backup-target setting
# when the cluster does not have one yet; backup suites skip if both are absent.
${BACKUP_TARGET_NFS_ENDPOINT}    %{BACKUP_TARGET_NFS_ENDPOINT=}

# LVM Addon manifest. Leave empty to derive the branch from the cluster
# release (v<major>.<minor>; dev builds use harvester master).
${LVM_ADDON_URL}                %{LVM_ADDON_URL=}

# NVIDIA Driver Toolkit Addon
${NVIDIA_TOOLKIT_IMAGE_REPO}    %{NVIDIA_TOOLKIT_IMAGE_REPO=nvidia/driver-toolkit}
${NVIDIA_TOOLKIT_IMAGE_TAG}     %{NVIDIA_TOOLKIT_IMAGE_TAG=v1.7-20260209}
${NVIDIA_TOOLKIT_DRIVER_LOCATION}   %{NVIDIA_TOOLKIT_DRIVER_LOCATION=http://HTTPENDPOINT/NVIDIA-Linux-x86_64-VERSION-vgpu-kvm.run}

# Rancher Integration
${RANCHER_ENDPOINT}             %{RANCHER_ENDPOINT=https://rancher.localhost}
${RANCHER_USERNAME}             %{RANCHER_USERNAME=admin}
${RANCHER_PASSWORD}             %{RANCHER_PASSWORD=password}
${RANCHER_WAIT_TIMEOUT}         1200

# Rancher AI / Harvester MCP
${OLLAMA_URL}        %{OLLAMA_URL=}
${OLLAMA_MODEL}      %{OLLAMA_MODEL=muse-glimmer:30b}
${GEMINI_API_KEY}    %{GEMINI_API_KEY=}
${GEMINI_MODEL}      %{GEMINI_MODEL=gemini-3.6-flash}

${RANCHER_AI_VERIFY_TLS}            %{RANCHER_AI_VERIFY_TLS=false}
${RANCHER_AI_CA_BUNDLE}             %{RANCHER_AI_CA_BUNDLE=}    # e.g. /path/to/rancher-ca.pem
${RANCHER_AI_CONNECT_TIMEOUT}       %{RANCHER_AI_CONNECT_TIMEOUT=30}
${RANCHER_AI_TIMEOUT}               %{RANCHER_AI_TIMEOUT=120}
${RANCHER_AI_MAX_RESPONSE_BYTES}    %{RANCHER_AI_MAX_RESPONSE_BYTES=2097152}

${AI_EVAL_THRESHOLD}    0.8
${AI_EVAL_TIMEOUT}      120

# RKE2 Version Configuration
${RKE2_VERSION}                %{RKE2_VERSION=v1.36}

# Windows RKE2 workers (test_rancher_windows_worker.robot). The suite is skipped
# unless WINDOWS_IMAGE_URL is set. The image must be a sysprepped Windows Server
# image with Cloudbase-Init, the QEMU guest agent (VMDP) and the Containers
# feature, e.g. the rke2 flavor of github.com/abonillabeeche/harvester-windows-cloudbase.
# Windows Server 2025 needs RKE2 v1.34.12+, v1.35.9+, v1.36.5+ or v1.37.1+.
${WINDOWS_IMAGE_URL}            %{WINDOWS_IMAGE_URL=}
${WINDOWS_WORKER_CPUS}          %{WINDOWS_WORKER_CPUS=4}
${WINDOWS_WORKER_MEMORY}        %{WINDOWS_WORKER_MEMORY=8}
${WINDOWS_WORKER_DISK}          %{WINDOWS_WORKER_DISK=40}

# KDM (Kontainer Driver Metadata) Configuration
# Set to a URL pointing to a custom data.json to override the Rancher rke-metadata-config.
${KDM_URL}                     %{KDM_URL=default}

# Ingress Controller: traefik (default, recommended by Rancher) or nginx
${INGRESS_CONTROLLER}           %{INGRESS_CONTROLLER=traefik}

# Chart Repository for import clusters
${CHART_REPO_URL}               %{CHART_REPO_URL=https://github.com/rancher/charts}
${CHART_REPO_BRANCH}            %{CHART_REPO_BRANCH=release-v2.15}
${CSI_CHART_VERSION}            %{CSI_CHART_VERSION=}
${CP_CHART_VERSION}             %{CP_CHART_VERSION=}

# RBAC Chart (harvester-rbac Helm chart deployed via Rancher Apps)
${RBAC_CHART_VERSION}           %{RBAC_CHART_VERSION=}
${RBAC_USER_PASSWORD}           %{RBAC_USER_PASSWORD=RbacTest1234!}


# IP Pool for LoadBalancer tests
${IP_POOL_SUBNET}               %{IP_POOL_SUBNET=192.168.1.0/24}
${IP_POOL_START}                %{IP_POOL_START=192.168.1.100}
${IP_POOL_END}                  %{IP_POOL_END=192.168.1.200}
${IP_POOL_GATEWAY}              %{IP_POOL_GATEWAY=192.168.1.254}
