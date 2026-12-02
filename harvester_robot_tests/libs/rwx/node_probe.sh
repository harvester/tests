#!/bin/sh
# Executed in a disposable host-network pod; host files are mounted read-only.
set +e
work=/run/rwx-probe
mkdir -p "$work"

host() {
    printf '\n=== %s ===\n' "$*"
    timeout -s KILL 5 chroot /host "$@"
    result=$?
    [ "$result" -eq 0 ] || echo "Command failed: exit $result"
}

rules() {
    host iptables-save -c
    host iptables-legacy-save -c
    host iptables-nft-save -c
    host nft list ruleset
    host conntrack -L -p tcp --dport 2049
    host sh -c 'grep -E "(sport|dport)=2049 " /proc/net/nf_conntrack'
}

host date -u
host ip -d link show
host ip -4 address show
host ip -4 route show table all
host ip rule show
host ip -s neigh show
host bridge vlan show
host bridge link show
# Expand these paths inside the host shell.
# shellcheck disable=SC2016
host sh -c 'for f in /proc/sys/net/ipv4/ip_forward \
    /proc/sys/net/ipv4/conf/*/rp_filter /proc/sys/net/ipv4/conf/*/forwarding \
    /proc/sys/net/bridge/bridge-nf-call-*; do
    [ ! -f "$f" ] || { printf "%s=" "$f"; cat "$f"; }
done'
host ss -lntp
host ps -eo pid,ppid,comm
echo '=== Rules before guest probes ==='
rules

# Keep only packet headers for the suite addresses. A missing host tool is logged.
timeout -s INT -k 2 60 chroot /host tcpdump -p -i any -nn -e -tttt -l -q \
    -s 96 -c 200 "$1" > "$work/packets" 2>&1 &
capture=$!
for _ in 1 2 3 4 5; do
    grep -q 'listening on' "$work/packets" && break
    kill -0 "$capture" 2>/dev/null || break
    sleep 1
done
touch "$work/ready"
echo '=== Capture ready; waiting for guest probes ==='
while kill -0 "$capture" 2>/dev/null && [ ! -f "$work/stop" ]; do
    sleep 1
done
kill -INT "$capture" 2>/dev/null
wait "$capture"
echo "=== Packet capture finished: exit $? ==="
cat "$work/packets"
echo '=== Rules after guest probes ==='
rules
host ip -s neigh show
