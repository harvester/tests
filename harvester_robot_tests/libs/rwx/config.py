"""Validate the independent RWX subnet before touching cluster-wide settings."""

import ipaddress
import json
import os
from dataclasses import dataclass


@dataclass
class Config:
    cluster_network: str
    uplink: str
    vlan: int
    cidr: str
    vm_address: str
    host_range: str
    vip_range: str
    exclude: list
    timeout: int

    @classmethod
    def from_env(cls):
        required = ["RWX_CLUSTER_NETWORK", "RWX_UPLINK", "RWX_VLAN_ID"]
        missing = [key for key in required if not os.getenv(key)]
        if missing:
            raise ValueError(f"Required lab configuration is missing: {', '.join(missing)}")
        config = cls(
            os.environ["RWX_CLUSTER_NETWORK"], os.environ["RWX_UPLINK"],
            int(os.environ["RWX_VLAN_ID"]),
            os.getenv("RWX_CIDR", "192.168.100.0/24"),
            os.getenv("RWX_VM_ADDRESS", "192.168.100.16/24"),
            os.getenv("RWX_HOST_RANGE", "192.168.100.240/29"),
            os.getenv("RWX_VIP_RANGE", "192.168.100.224/28"),
            json.loads(os.getenv("RWX_EXCLUDE", '["192.168.100.1/32","192.168.100.16/28"]')),
            int(os.getenv("RWX_RECOVERY_TIMEOUT", "600")),
        )
        config.validate()
        return config

    def validate(self):
        if not 1 <= self.vlan <= 4094:
            raise ValueError("RWX_VLAN_ID must be in 1..4094")
        if self.timeout <= 0:
            raise ValueError("RWX_RECOVERY_TIMEOUT must be positive")
        subnet = ipaddress.ip_network(self.cidr)
        vm = ipaddress.ip_interface(self.vm_address)
        if subnet.version != 4 or vm.network != subnet:
            raise ValueError("RWX requires IPv4 and a VM address in RWX_CIDR with its prefix")
        excluded = self.check_ranges(subnet)
        if vm.ip in (subnet.network_address, subnet.broadcast_address):
            raise ValueError("RWX_VM_ADDRESS must be a usable host address")
        if not any(vm.ip in item for item in excluded):
            raise ValueError("RWX_VM_ADDRESS must be reserved by RWX_EXCLUDE")
        # CI supplies its outer networks so an independent subnet cannot collide
        # with admin DHCP, management addresses, or the runner's bridge addresses.
        for value in os.getenv("RWX_LAB_CIDRS", "").split(","):
            if value and subnet.overlaps(ipaddress.ip_network(value, strict=False)):
                raise ValueError(f"RWX_CIDR overlaps lab network {value}")

    def check_ranges(self, subnet):
        if not isinstance(self.exclude, list) or not self.exclude:
            raise ValueError("RWX_EXCLUDE must be a nonempty JSON list of CIDRs")
        excluded = [ipaddress.ip_network(value) for value in self.exclude]
        hosts = ipaddress.ip_network(self.host_range)
        vips = ipaddress.ip_network(self.vip_range)
        ranges = [hosts, vips, *excluded]
        for index, current in enumerate(ranges):
            if current.version != 4 or not current.subnet_of(subnet):
                raise ValueError(f"{current} must be inside {subnet}")
            for other in ranges[index + 1:]:
                if current.overlaps(other):
                    raise ValueError(f"RWX address ranges overlap: {current}, {other}")
        return excluded

    def setting(self):
        return {
            "share-storage-network": False,
            "network": {
                "clusterNetwork": self.cluster_network, "vlan": self.vlan,
                "range": self.cidr, "exclude": self.exclude,
            },
            "hostIPRange": self.host_range, "vipRange": self.vip_range,
        }
