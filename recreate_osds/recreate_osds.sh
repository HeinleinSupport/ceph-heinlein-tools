#!/bin/bash
#
# (c) 2026 Heinlein Consulting GmbH
#          Robert Sander <r.sander@heinlein-support.de>
#
# GPL 2.0
#
# https://docs.clyso.com/docs/kb/cephadm/how-to-recreate-osds/
#

HOSTNAME="$1"

if [ -z "$HOSTNAME" ]; then
  echo "Please give a hostname as argument"
  exit 1
fi

set -x

OSDS=$( ceph osd tree-from $HOSTNAME | awk '/osd\./ { print $1;}' | sort -n )

ceph osd set norebalance
ceph balancer off
ceph osd out $OSDS

upmap-remapped.py | bash -x
sleep 2s
upmap-remapped.py | bash -x

ceph osd unset norebalance
ceph balancer on

# read -p "Press ENTER to continue when rebalancing has finished: " e

while [ $( ceph osd df tree $HOSTNAME --format=json | jq 'def osd_pgs: [.nodes[] | select(.type == "osd") | .pgs]; def osd_pgs_sum: osd_pgs | add // 0; osd_pgs_sum' ) -ne 0 ]; do
  sleep 10s
done

SPECS=$( for o in $OSDS; do ceph osd metadata $o | jq -r .osdspec_affinity; done | sort -u )

ceph osd set norebalance
ceph balancer off

for s in $SPECS; do
  ceph orch set-unmanaged osd.$s
done

ceph orch osd rm $OSDS --replace --zap
ceph orch osd rm status

# read -p "Press ENTER to continue when OSDs have been removed: " e

while ceph orch osd rm status | grep $HOSTNAME; do
  sleep 10s
done

for s in SPECS; do
  ceph orch set-managed osd.$s
done

# Waiting for new OSDs

NEWOSDS=$( ceph osd tree-from $HOSTNAME | awk '/osd\./ { print $1;}' | sort -n )
while [ "$OSDS" != "$NEWOSDS" ]; do
  sleep 10
  NEWOSDS=$( ceph osd tree-from $HOSTNAME | awk '/osd\./ { print $1;}' | sort -n )
done

ceph osd in $OSDS

upmap-remapped.py  | bash -x
sleep 2s
upmap-remapped.py  | bash -x

ceph osd unset norebalance
ceph balancer on

