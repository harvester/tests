---
title: Installer shows NIC link speed in the Management NIC list
---

* Related issues: [#12545](https://github.com/harvester/harvester/issues/12545) [ENHANCEMENT] Installer: show NIC link speed in the Management NIC list

## Category:
* Installation

## Environment Setup
* A bare-metal node with at least two NICs that are up at different speeds (for example 1 GbE and 25 GbE) and at least one NIC without a cable.
* Optional: a VM with virtio NICs, to check NICs that report no speed.

## Verification Steps
1. Boot the Harvester ISO and select **Create a new Harvester cluster** (repeat with **Join an existing Harvester cluster**).
1. Continue to the **Configure network** page.
1. On **Management NIC**, press **Tab** to open the list.
1. Note the speeds shown. After the installation, SSH to the node and compare them with the kernel values (cabling unchanged):
    ```
    for n in /sys/class/net/*; do [ -e $n/device ] && echo "$(basename $n) $(cat $n/operstate) $(cat $n/speed 2>/dev/null)"; done
    ```
1. Select one or more NICs that are up, complete the installation, and check the management bond after the first boot (`ip link show mgmt-bo`, `/oem/harvester.config` > `os.install.managementInterface.interfaces`).
1. Repeat with a PXE / automatic install (`install.automatic: true`) using `install.managementInterface.interfaces` with NIC names.

## Expected Results
1. Each NIC that is up and reports a speed shows it after the state, for example:
    ```
    [ ] enP7s7(4c:bb:47:2d:d8:fb, up, 10 Gb/s)
    [ ] enp1s0f0np0(4c:bb:47:2d:d8:fc, down)
    [ ] enp1s0f1np1(4c:bb:47:2d:d8:fd, up, 200 Gb/s)
    ```
    ![installer NIC list](https://raw.githubusercontent.com/abonillabeeche/harvester/assets-link-speed/installer-after.png)
1. Speeds below 1 Gb/s show in Mb/s (for example `100 Mb/s`); 2.5 GbE shows `2.5 Gb/s`.
1. NICs that are down, and NICs that report no speed (`-1`, for example many virtio NICs), show the previous label `name(MAC, state)` with no speed.
1. The speed in the list matches `/sys/class/net/<nic>/speed` (Mb/s) for every NIC.
1. The selected NICs are saved by name as before; the management bond comes up with the selected NICs after the first boot.
1. Automatic installs are not affected.
