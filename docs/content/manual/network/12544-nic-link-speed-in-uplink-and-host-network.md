---
title: Show NIC link speed in the cluster network Uplink NIC list and the host Network tab
---

* Related issues: [#12544](https://github.com/harvester/harvester/issues/12544) [ENHANCEMENT] Show NIC link speed in the cluster network Uplink NIC list and host Network tab

## Category:
* Network

## Environment Setup
* Bare-metal nodes with at least two NICs that are up at different speeds (for example 10 GbE and 25 GbE), and at least one NIC without a cable. Nested environments work too, but virtio NICs often report no speed, so only the "no speed" cases can be checked there.
* For the multi-node range case: a NIC with the same name that runs at different speeds on two nodes (for example a port that negotiates 10 GbE on one node and 25 GbE on another).
* An automated check of the backend part is in `harvester_robot_tests/tests/regression/network/test_link_monitor_speed.robot`.

## Verification Steps
1. SSH to each node and record the speed of every NIC:
    ```
    for n in /sys/class/net/*; do [ -e $n/device ] && echo "$(basename $n) $(cat $n/operstate) $(cat $n/speed 2>/dev/null)"; done
    ```
    A NIC without carrier prints `-1` (or nothing) as speed.
1. Check the `nic` link monitor:
    ```
    kubectl get linkmonitor nic -o yaml
    ```
1. Go to **Networks > Cluster Networks**, create a cluster network `cn1`, and select **Create Network Configuration** on it.
1. Open the **Uplink** tab and the **NIC** drop-down.
1. In **Node Selector**, select only the nodes where a NIC has the same name and different speeds, then reopen the **NIC** drop-down.
1. Select a NIC that is up (and, if available, also a NIC without a cable), create the network configuration, and wait for it to become ready.
1. Go to **Hosts**, open a node, and select the **Network** tab.
1. Unplug the cable of the NIC used in step 6 (or run `ip link set <nic> down` on the node), wait about 10 seconds, and check the link monitor and the **Hosts > Network** tab again. Plug the cable back in (or `ip link set <nic> up`).
1. Change the speed of a NIC if the switch allows it (for example force 10 GbE on a 25 GbE port), wait for the link to come back, and check the link monitor and the **NIC** drop-down again.

## Expected Results
1. In `status.linkStatus.<node>`, every NIC whose `/sys/class/net/<nic>/speed` is a positive number has `speed: <same number>` (Mb/s). NICs that print `-1` or nothing have no `speed` field.
    ```
    - index: 5
      mac: 08:c0:eb:b2:4f:e7
      name: enp59s0f1np1
      speed: 25000
      state: up
      type: device
    - index: 6
      mac: e4:43:4b:62:d5:12
      name: eno3
      state: down
      type: device
    ```
1. The **NIC** drop-down shows the speed after the state, for example `enp59s0f1np1 (Up, 25 Gb/s)`. Speeds below 1 Gb/s show in Mb/s (`425 Mb/s`). NICs that are down show `(Down)` with no speed and stay disabled, as before. NICs that are members of the management bond are not listed, as before.
    ![uplink NICs](https://raw.githubusercontent.com/abonillabeeche/harvester/assets-link-speed/ui-uplink-nics.png)
1. When the selected nodes report different speeds for the same NIC, the label shows the range, for example `(Up, 10-25 Gb/s)`. When all selected nodes report the same speed, it shows one value.
1. The network configuration is created as before; the NIC labels do not change what is saved (`spec.uplink.nics` holds only NIC names).
1. The **Network** tab shows a **Link speed** field for each link that has a speed (for example the `cn1-bo` bond and `cn1-br` bridge at `25 Gb/s`), and no **Link speed** field for links without a speed.
    ![host network](https://raw.githubusercontent.com/abonillabeeche/harvester/assets-link-speed/ui-host-network.png)
1. After the link goes down, its `speed` is removed from the link monitor (unless the driver still reports a speed in sysfs; the value must always match sysfs), and the UI shows `(Down)` / no **Link speed**. After the link comes back, the speed is shown again.
1. The new speed is shown after the link renegotiates.

### Upgrade / compatibility
1. On a cluster where the UI is upgraded before the network controller (or with an older controller), the NIC labels fall back to the previous format (`eno1 (Up)`) and nothing breaks.
