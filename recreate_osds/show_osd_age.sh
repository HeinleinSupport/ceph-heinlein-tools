#!/bin/bash
#
# (c) 2026 Heinlein Consulting GmbH
#          Robert Sander <r.sander@heinlein-support.de>
#
# GPL 2.0
#
# https://docs.clyso.com/docs/kb/cephadm/how-to-recreate-osds/
#

OSDHOST="$1"

if [ -z "$OSDHOST" ]; then
  echo "Please give a hostname as argument"
  exit 1
fi

set -x

ceph osd tree-from $OSDHOST | awk '/osd\./ { print $1;}' | sort -n | while read o ; do
  echo $o
  ceph osd metadata $o | jq -r .created_at
done
