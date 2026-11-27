#!/usr/bin/python3

# Original on https://codeberg.org/sur5r/ceph-osd-lockbox-key-rotate/

# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright: (c) 2026 Jakob Haufe <sur5r@sur5r.net>

import configparser
import re
import os.path
from ceph_volume.api import lvm
from ceph_volume import process


def enumerate_osds() -> dict:
    lvs = lvm.get_lvs()
    osds = dict()

    for lv in lvs:
        # Skip LVs not managed by ceph-volume (e.g. root/swap volumes)
        osd_id = lv.tags.get("ceph.osd_id")
        osd_uuid = lv.tags.get("ceph.osd_fsid")
        if osd_id is None or osd_uuid is None:
            continue
        if not osd_id in osds.keys():
            osds[osd_id] = osd_uuid
        else:
            if osds[osd_id] != osd_uuid:
                raise RuntimeError(f"Contradicting UUIDs for OSD {osd_id}, aborting!")
            else:
                pass

    return osds


def update_osd_lockbox_key(lvs: list):
    osd_uuid = lvs[0].tags["ceph.osd_fsid"]

    old_secret = lvs[0].tags["ceph.cephx_lockbox_secret"]

    print(f"Old secret: {old_secret}")

    new_secret = rotate_osd_lockbox_key(osd_uuid)

    print(f"New secret: {new_secret}")

    for lv in lvs:
        print(f"Updating {lv}")
        lv.set_tag("ceph.cephx_lockbox_secret", new_secret)

    cluster_id = lvs[0].tags["ceph.cluster_fsid"]
    osd_id = lvs[0].tags["ceph.osd_id"]

    lockbox_keyring_file = f"/var/lib/ceph/{cluster_id}/osd.{osd_id}/lockbox.keyring"

    if os.path.exists(lockbox_keyring_file):
        print(f"Updating {lockbox_keyring_file}")
        with open(lockbox_keyring_file, "w") as lockbox_keyring:
            lockbox_keyring.write(f"[client.osd-lockbox.{osd_uuid}]\n")
            lockbox_keyring.write(f"    key = {new_secret}\n")


def rotate_osd_lockbox_key(osd_uuid: str) -> str:
    stdout, stderr, returncode = process.call(
        [
            "ceph",
            "auth",
            "rotate",
            "--key-type=aes256k",
            f"client.osd-lockbox.{osd_uuid}",
        ],
        show_command=True,
    )

    if returncode != 0:
        raise RuntimeError(f"Failed to rotate key for OSD {osd_uuid}")

    cp = configparser.ConfigParser()
    cp.read_string("\n".join(stdout))

    return cp.get(cp.sections()[0], "key")


def main():
    osds = enumerate_osds()

    for osd_id, osd_uuid in osds.items():
        print(f"Checking OSD {osd_id}")

        lvs = lvm.get_lvs(tags={"ceph.osd_fsid": osd_uuid})

        lockbox_secret = lvs[0].tags.get("ceph.cephx_lockbox_secret")

        if not lockbox_secret:
            print(f"OSD {osd_id} has no lockbox secret (not encrypted?), skipping")
            continue

        # Heuristic match, aes256k keys are longer and do not start with AQ
        if re.match("^AQ", lockbox_secret) or len(lockbox_secret) == 40:
            ans = input("Old key detected, do you want to rotate it now? [y/N] ")

            if ans == "y":
                update_osd_lockbox_key(lvs)


if __name__ == "__main__":
    main()
