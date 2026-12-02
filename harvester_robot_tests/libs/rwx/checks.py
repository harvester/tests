"""Polling and assertions shared by the RWX scenario components."""

import json
import time

from kubernetes.client.rest import ApiException

from crd import get_cr, get_cluster_cr


HARVESTER = "harvesterhci.io"
NETWORK = "network.harvesterhci.io"
LONGHORN = "longhorn.io"
SYSTEM = "harvester-system"
LH_SYSTEM = "longhorn-system"
NET_STATUS = "k8s.v1.cni.cncf.io/network-status"
NET_ATTACH = "k8s.v1.cni.cncf.io/networks"
VOLUME_LABEL = "harvesterhci.io/rwx-vol-service"


def get_resource(group, plural, name, namespace=None, version="v1beta1"):
    if namespace:
        return get_cr(group, version, namespace, plural, name)
    return get_cluster_cr(group, version, plural, name)


def wait_for(description, check, timeout=600):
    deadline = time.monotonic() + timeout
    last_error = "not observed"
    while True:
        try:
            result = check()
            assert time.monotonic() <= deadline, "Condition completed after its deadline"
            return result
        except AssertionError as error:
            last_error = str(error)
        except ApiException as error:
            if error.status != 404:
                raise
            last_error = str(error)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise AssertionError(f"Timed out waiting for {description}: {last_error}")
        time.sleep(min(3, remaining))


def absent(read):
    try:
        read()
    except ApiException as error:
        if error.status == 404:
            return
        raise
    raise AssertionError("Resource still exists")


def condition_ready(conditions):
    return any(c.get("type", "").lower() == "ready" and c.get("status") == "True"
               for c in conditions or [])


def rwx_ip(pod, nad):
    networks = json.loads((pod.metadata.annotations or {}).get(NET_STATUS, "[]"))
    addresses = [ip for network in networks if network.get("name") == nad
                 for ip in network.get("ips", [])]
    assert len(addresses) == 1, f"No unique RWX address for {pod.metadata.name}: {networks}"
    return addresses[0].split("/")[0]


def assert_replacement(before, after):
    assert after["pod_uid"] != before["pod_uid"], "Share Manager was not replaced"
    assert after["pod_ip"] != before["pod_ip"], "Replacement reused the old RWX IP"
    assert after["vip"] == before["vip"], "Service VIP changed"
    assert after["service_uid"] == before["service_uid"], "VIP Service was recreated"
