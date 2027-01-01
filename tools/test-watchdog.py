#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Origin: os-watchdog (https://github.com/AbdelmonemAwad/os-watchdog). These lines bind every copy
# of this file and every work made from it or from any part of it, whole or in excerpt: a port, a
# translation into any human or programming language, a rewording, a restructuring or a rewrite, and
# anything an automated system - a machine-learning model, a code or text generator - produces with
# this file or any part of it as its input. Each such work keeps these lines and the BSD-2-Clause
# licence text, as the licence's first condition requires. Removing, shortening or rewording these
# lines, or presenting such a work without them, infringes the author's copyright.
"""The plugin's scripts against files in a temporary directory, no OPNsense and no chipset:

  * reset_reason.py boot - the "watchdog" field of every record it keeps (true with bit 25, false
    with a value read without it, null with nothing read), and its line in the system log when true,
    whether it read the register itself (a file stands in for it) or took os-xgs-npu's record;
  * status.py - os-xgs-npu's coprocessor watchdog (xgs.general.fastpath_restart) as the page shows
    it: null without os-xgs-npu, its default 1 where the configuration has none, each choice as set,
    0 for a value that is not one, and the page's line for each; and the timer: none until both drivers are
    loaded is one Apply may still find, and after that none this host has;
  * on by default: Watchdog.xml's defaults, and a config.xml with no Watchdog section (or none at
    all) taken as on by status.py and by watchdog.sh, whose "status" alone runs here (it reads and
    never arms); off only where the section says 0, and watchdog.sh says that of a config.xml being
    saved too: one without its end is waited for;
  * on Intel, reset_reason.py's record of what ichwd said as it attached, against kernel messages as
    OPNsense 26.7 printed them in qemu: this boot's only, after the last boot tag; true with its line
    where ichwd attached in the boot before, false where it attached without it, null where it did not
    attach or the line may be an earlier reset's - the boot before's record, where its messages are
    gone, taken only where the mark of the start hook 07 names it; "boot" before the driver is loaded
    keeps no record, only that mark, "ichwd" after it keeps one record a boot; nothing in a virtual
    machine or on AMD; the page, the start hook 10 and both installers.

POSIX only (os.pread, as on the firewall): run it on Linux or FreeBSD, or under WSL.

    python3 tools/test-watchdog.py"""
import contextlib
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SCRIPTS = os.path.join(ROOT, 'src', 'opnsense', 'scripts', 'watchdog')
failures = 0


def check(name, got, want):
    global failures
    ok = got == want
    failures += 0 if ok else 1
    print('%s %s%s' % ('ok  ' if ok else 'FAIL', name, '' if ok else ' - got %r, want %r' % (got, want)))


if not hasattr(os, 'pread'):
    print('FAIL this test needs a POSIX Python (os.pread): run it on Linux or FreeBSD, or under WSL')
    sys.exit(1)

TOP = tempfile.mkdtemp(prefix='os-watchdog-test-')
MEM = os.path.join(TOP, 'mem')
DMESG = os.path.join(TOP, 'dmesg.boot')
KEPT = os.path.join(TOP, 'db', 'reset-reason.json')
BOOTS = os.path.join(TOP, 'db', 'boots.json')
SHUTDOWN = os.path.join(TOP, 'db', 'shutdown.json')
PROJECT = os.path.join(TOP, 'xgs', 'reset_reason.py')
PROJECT_KEPT = os.path.join(TOP, 'xgs-db', 'reset-reason.json')
BOOT = 1763337600

os.environ.update({
    'XGS_RESET_MEM': MEM, 'XGS_RESET_OFFSET': '0', 'XGS_RESET_DMESG': DMESG, 'XGS_RESET_STATE': KEPT,
    'XGS_RESET_PROJECT': PROJECT, 'XGS_RESET_PROJECT_STATE': PROJECT_KEPT, 'XGS_RESET_VM_GUEST': 'none',
    'XGS_RESET_BOOTS': BOOTS, 'XGS_RESET_SHUTDOWN': SHUTDOWN,
})
with open(DMESG, 'w', encoding='utf-8') as handle:
    handle.write('CPU: AMD Ryzen Embedded\n  Origin="AuthenticAMD"  Id=0x810f81  Family=0x17  Model=0x18\n')


def load(name):
    spec = importlib.util.spec_from_file_location(name.replace('-', '_'), os.path.join(SCRIPTS, name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


rr = load('reset_reason')
logged = []
rr.log = logged.append
rr.boot_time = lambda: BOOT
# The kernel's environment as kenv(1) keeps it for one boot: the loader starts every boot with it anew,
# so a new boot here starts with it empty (KENV.clear())
KENV = {}
rr.kenv_get = KENV.get
rr.kenv_set = KENV.__setitem__


def register(value):
    """The register as the file standing in for it holds it, and nothing else changed."""
    with open(MEM, 'wb') as handle:
        handle.write(value.to_bytes(4, 'little'))


def chipset(value):
    """A new boot: the register as the file standing in for it holds it; no record kept yet, no mark of
    a boot, no shutdown line, the kernel's environment empty, os-xgs-npu absent."""
    register(value)
    for path in (KEPT, BOOTS, SHUTDOWN, PROJECT, PROJECT_KEPT):
        if os.path.exists(path):
            os.remove(path)
    KENV.clear()
    del logged[:]


def kept():
    with open(KEPT, encoding='utf-8') as handle:
        return json.load(handle)


def project(record):
    """os-xgs-npu installed, and what it kept at this boot (None: nothing)."""
    for path in (PROJECT, PROJECT_KEPT):
        os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(PROJECT, 'w', encoding='utf-8') as handle:
        handle.write('# stands in for os-xgs-npu\n')
    if record is not None:
        with open(PROJECT_KEPT, 'w', encoding='utf-8') as handle:
            json.dump(record, handle)


def said():
    return [line for line in logged if line.startswith('the hardware watchdog reset this host')]


def before(value='0x00080800', cleared=True, after='0x00000800', read_by='os-watchdog'):
    """The record of the boot before this one, as it was kept then."""
    os.makedirs(os.path.dirname(KEPT), exist_ok=True)
    with open(KEPT, 'w', encoding='utf-8') as handle:
        json.dump({'boot': BOOT - 86400, 'read_at': BOOT - 86380, 'value': value, 'cleared': cleared,
                   'after': after, 'read_by': read_by}, handle)


# ---------------------------------------------------------------- 1. the "watchdog" field (fix-13)

check('by_watchdog: bit 25 set', rr.by_watchdog(0x02000800), True)
check('by_watchdog: as the record keeps it', rr.by_watchdog('0x02080800'), True)
check('by_watchdog: a reboot', rr.by_watchdog('0x00080800'), False)
check('by_watchdog: nothing read', rr.by_watchdog(None), None)
check('by_watchdog: every bit set is nothing answering', rr.by_watchdog('0xffffffff'), None)

chipset(0x02000800)
before()
rr.at_boot()
record = kept()
check('read by this plugin, bit 25: watchdog true', (record.get('watchdog'), record.get('read_by')),
      (True, 'os-watchdog'))
check('read by this plugin, bit 25: its line in the system log', len(said()), 1)
check('read by this plugin, bit 25: the line names the reader', 'read by os-watchdog' in ''.join(said()), True)
with open(BOOTS, encoding='utf-8') as handle:
    mark = json.load(handle)
check('read by this plugin: the mark of this boot left, as on Intel since 2026-11-17, named in the kernel\'s '
      'environment', (mark.get('boot'), mark.get('boot_id'), record.get('boot_id')),
      (BOOT, KENV.get(rr.BOOT_ID), KENV.get(rr.BOOT_ID)))
check('the name is a random word of 16 hex digits, nothing of the clock in it',
      bool(re.fullmatch(r'[0-9a-f]{16}', KENV.get(rr.BOOT_ID) or '')), True)

# a bit 25 that may be one an earlier boot left: null, no line - not a reset to report
for name, earlier in (('no record of the boot before (a first boot)', None),
                      ('the boot before read nothing', {'value': None}),
                      ('the boot before could not clear its bit 25', {'value': '0x02080800', 'cleared': False, 'after': None}),
                      ('the boot before still read bit 25 after clearing', {'value': '0x02080800', 'after': '0x02000800'})):
    chipset(0x02000800)
    if earlier is not None:
        before(**earlier)
    rr.at_boot()
    check('read by this plugin, bit 25, %s: watchdog null, no line' % name, (kept().get('watchdog'), said()), (None, []))
chipset(0x02000800)
before(value='0x00000800', cleared=False, after=None)
rr.at_boot()
check('read by this plugin, bit 25, the boot before could not clear but had no bit 25: watchdog true',
      kept().get('watchdog'), True)

chipset(0x00080800)
rr.at_boot()
check('read by this plugin, a reboot: watchdog false', kept().get('watchdog'), False)
check('read by this plugin, a reboot: no watchdog line', said(), [])

chipset(0)
rr.at_boot()
check('read by this plugin, no cause: watchdog false', (kept().get('value'), kept().get('watchdog')),
      ('0x00000000', False))

chipset(0xFFFFFFFF)
rr.at_boot()
check('nothing answers: no record kept, no watchdog line', (os.path.exists(KEPT), said()), (False, []))

chipset(0x02000800)
project({'boot': BOOT, 'read_at': BOOT + 20, 'value': '0x02080800', 'bits': rr.decode(0x02080800),
         'cleared': True, 'after': '0x00000800', 'read_by': 'os-xgs-npu'})
before(read_by='os-xgs-npu')
rr.at_boot()
record = kept()
check("os-xgs-npu's record, bit 25: watchdog true, kept as os-xgs-npu's",
      (record.get('watchdog'), record.get('read_by'), record.get('value')), (True, 'os-xgs-npu', '0x02080800'))
check("os-xgs-npu's record, bit 25: the line names os-xgs-npu", 'read by os-xgs-npu' in ''.join(said()), True)
with open(MEM, 'rb') as handle:
    check("os-xgs-npu's record: the register left alone", handle.read(), (0x02000800).to_bytes(4, 'little'))

chipset(0)
project({'boot': BOOT, 'read_at': BOOT + 20, 'value': '0x00080800', 'bits': rr.decode(0x00080800),
         'read_by': 'os-xgs-npu'})
rr.at_boot()
check("os-xgs-npu's record, a reboot: watchdog false", (kept().get('watchdog'), said()), (False, []))

chipset(0)
project(None)
rr.at_boot()
check('os-xgs-npu kept none for this boot: watchdog null', ('watchdog' in kept(), kept().get('watchdog'), said()),
      (True, None, []))

chipset(0)
project({'boot': BOOT - 86400, 'value': '0x02000800', 'read_by': 'os-xgs-npu'})
rr.at_boot()
check("os-xgs-npu's record of another boot: watchdog null", kept().get('watchdog'), None)

chipset(0)
project({'boot': BOOT, 'read_at': BOOT + 20, 'value': '0xffffffff', 'read_by': 'os-xgs-npu'})
before()
rr.at_boot()
check("os-xgs-npu's record, every bit set (nothing answers): watchdog null, no line", (kept().get('watchdog'), said()),
      (None, []))

# os-xgs-npu's mark in the kernel's environment names its record of this boot, whatever the clock did: a step
# between the two boot hooks moves kern.boottime, and the record is still this boot's
real_mark = rr.project_mark
chipset(0)
project({'boot': BOOT - 3600, 'read_at': BOOT - 3580, 'value': '0x02080800', 'read_by': 'os-xgs-npu'})
before()
rr.project_mark = lambda: str(BOOT - 3580)
try:
    rr.at_boot()
    marked = (kept().get('value'), kept().get('watchdog'))
    chipset(0)
    project({'boot': BOOT, 'read_at': BOOT + 20, 'value': '0x02080800', 'read_by': 'os-xgs-npu'})
    before()
    rr.project_mark = lambda: str(BOOT + 999)
    rr.at_boot()
    other = (kept().get('value'), kept().get('watchdog'))
finally:
    rr.project_mark = real_mark
check("os-xgs-npu's mark names its read_at: its record is this boot's, the clock stepped or not", marked,
      ('0x02080800', True))
check("os-xgs-npu's mark names another read: its record is not this boot's", other, (None, None))
chipset(0)
project({'boot': BOOT, 'read_at': BOOT + 20, 'value': '0x00080800', 'read_by': 'os-xgs-npu'})
rr.at_boot()
check("os-xgs-npu's record: kept with this boot's name and whether the boot before ended in order",
      (kept().get('boot_id'), 'orderly' in kept()), (KENV.get(rr.BOOT_ID), True))

# ---------------------------------------------------------------- 1b. a boot by its name; an orderly shutdown (#701)


def new_boot(value, boottime=BOOT):
    """The host restarts: the register as the chipset left it, the kernel's environment empty again (the
    loader gives every boot its own), kern.boottime as the new boot has it; what was kept on disk stays."""
    register(value)
    KENV.clear()
    rr.boot_time = lambda: boottime
    del logged[:]


def shutdown_line():
    with open(SHUTDOWN, encoding='utf-8') as handle:
        return json.load(handle)


try:
    # a second `boot` in one boot (an installer's) after ntpd stepped the clock: kern.boottime moved an hour,
    # back or on; the boot's name did not, and the record read first stays - not the register it cleared
    for name, step in (('back', -3600), ('on', 3600)):
        chipset(0x00080800)
        rr.at_boot()
        first = kept()
        register(0)
        del logged[:]
        rr.boot_time = lambda: BOOT + step
        rr.at_boot()
        check('boot again in one boot, the clock stepped %s an hour: the record read first stays' % name,
              (kept(), [line for line in logged if 'last reset' in line]), (first, []))
        check('boot again in one boot, the clock stepped %s an hour: the mark as it was' % name,
              (rr.kept_now(BOOTS).get('boot'), rr.kept_now(BOOTS).get('boot_id')), (BOOT, first.get('boot_id')))
        rr.boot_time = lambda: BOOT
    # and the other way: a new boot whose kern.boottime falls within five seconds of the boot before's (the
    # clock put back between them) is a new boot by its name, and its register is read
    chipset(0x00080800)
    rr.at_boot()
    before_name = kept().get('boot_id')
    new_boot(0x02000800, BOOT + 2)
    rr.at_boot()
    check("a new boot 2 s of kern.boottime from the boot before's: read, by its name", (
        kept().get('value'), kept().get('boot_id') not in (None, before_name), rr.kept_now(BOOTS).get('before_id')),
        ('0x02000800', True, before_name))

    # the line of the stop hook 24: an orderly shutdown names its boot, and the next boot says so
    chipset(0x00080800)
    rr.at_boot()
    check('the first boot named: whether the boot before ended in order cannot be told (null)',
          (kept().get('orderly'), rr.kept_now(BOOTS).get('orderly')), (None, None))
    first_name = kept().get('boot_id')
    rr.main(['reset_reason.py', 'shutdown'])
    check('shutdown: the line names this boot', shutdown_line().get('boot_id'), first_name)
    new_boot(0x00080800)
    rr.at_boot()
    check('the boot after an orderly shutdown: orderly true, in the mark and the record',
          (kept().get('orderly'), rr.kept_now(BOOTS).get('orderly'), rr.kept_now(BOOTS).get('before_id')),
          (True, True, first_name))
    # this boot ends with no shutdown line of its own (a panic's restart, or a reset): the line names the
    # boot before it, not this one
    new_boot(0x00080800)
    rr.at_boot()
    check('the boot after one that reached no stop hook 24: orderly false', kept().get('orderly'), False)
    # the clock put back an hour within a boot that ends in order: its line falls, by the clock, before the
    # boot's start (what #701 saw) - only the names are compared, and it is orderly
    rr.boot_time = lambda: BOOT - 3600
    rr.main(['reset_reason.py', 'shutdown'])
    new_boot(0x00080800)
    rr.at_boot()
    check('an orderly shutdown after the clock went back an hour in its boot: orderly true, by its name',
          kept().get('orderly'), True)
    # a line that names no boot (kenv kept nothing then), and a boot before named by no mark (a version
    # before this): neither tells - null, never false
    with open(SHUTDOWN, 'w', encoding='utf-8') as handle:
        json.dump({'boot_id': None, 'at': BOOT + 50}, handle)
    new_boot(0x00080800)
    rr.at_boot()
    check('a shutdown line with no name: orderly null', kept().get('orderly'), None)
    rr.main(['reset_reason.py', 'shutdown'])
    with open(BOOTS, 'w', encoding='utf-8') as handle:
        json.dump({'boot': BOOT - 86400, 'before': None}, handle)
    new_boot(0x00080800)
    rr.at_boot()
    check('the boot before marked by a version before this, with no name: orderly null',
          (kept().get('orderly'), rr.kept_now(BOOTS).get('before')), (None, BOOT - 86400))
    check('a shutdown line that names another boot: orderly false',
          (rr.orderly_before('0123456789abcdef'), bool(shutdown_line().get('boot_id'))), (False, True))
    os.remove(SHUTDOWN)
    check('no shutdown line at all, the boot before named: orderly false', rr.orderly_before('0123456789abcdef'), False)
    check('the boot before has no name: orderly null, whatever the line says', rr.orderly_before(None), None)
    KENV[rr.BOOT_ID] = 'not-a-name'
    check('a name not of the form a boot is given is no name', rr.boot_id(), None)

    # a snapshot (a boot environment) made in a boot and started later: it holds the mark of that boot and the
    # line of the one before it; the line of the boot that ended just now is in the system it was left in
    def boot_from(root):
        new_boot(0x00080800)
        KENV[rr.ROOT] = root
        rr.at_boot()
        return kept().get('orderly')

    chipset(0x00080800)
    first, other = 'zfs:zroot/ROOT/default', 'zfs:zroot/ROOT/20261226'
    boot_from(first)
    rr.main(['reset_reason.py', 'shutdown'])
    check('two boots of one system: orderly true, the root file system in the mark',
          (boot_from(first), rr.kept_now(BOOTS).get('root')), (True, first))
    snapshot = {}
    for path in (BOOTS, SHUTDOWN, KEPT):
        with open(path, 'rb') as handle:
            snapshot[path] = handle.read()
    rr.main(['reset_reason.py', 'shutdown'])
    left = {}
    for path in snapshot:
        with open(path, 'rb') as handle:
            left[path] = handle.read()
        with open(path, 'wb') as handle:
            handle.write(snapshot[path])
    check('the first start of the snapshot, after an orderly reboot: it cannot tell (null), and is not a restart without '
          'an orderly shutdown', boot_from(other), None)
    check('and its mark names the boot it was made in by its time alone',
          [rr.kept_now(BOOTS).get(key) for key in ('root', 'before', 'before_id', 'orderly')],
          [other, json.loads(snapshot[BOOTS].decode())['boot'], None, None])
    rr.main(['reset_reason.py', 'shutdown'])
    check('the next boot of the snapshot: orderly true', boot_from(other), True)
    check('and one that reached no stop hook 24 is said: orderly false', boot_from(other), False)
    for path in left:
        with open(path, 'wb') as handle:
            handle.write(left[path])
    check('back in the system it was left in: its own last boot is the one before', boot_from(first), True)

    # the line cannot be written, as on a full disk: the next boot cannot tell, and does not call it one without
    # an orderly shutdown
    rr.SHUTDOWN = os.path.join(KEPT, 'no-room')
    rr.main(['reset_reason.py', 'shutdown'])
    rr.SHUTDOWN = SHUTDOWN
    check("a shutdown whose line cannot be written: this boot's mark is gone, and nothing half written is left",
          (os.path.exists(BOOTS), [name for name in os.listdir(os.path.dirname(BOOTS)) if name.endswith('.new')]), (False, []))
    check('the boot after it: orderly null', (boot_from(first), kept().get('value')), (None, '0x00080800'))

    # `mark`, from the installers: names the boot and marks it, reads nothing; once a boot
    chipset(0x02000800)
    rr.main(['reset_reason.py', 'mark'])
    mark = rr.kept_now(BOOTS)
    with open(MEM, 'rb') as handle:
        check('mark: the boot named and marked, no record, the register as it was',
              (bool(mark.get('boot_id')), mark.get('boot_id') == KENV.get(rr.BOOT_ID), os.path.exists(KEPT),
               handle.read()), (True, True, False, (0x02000800).to_bytes(4, 'little')))
    rr.at_boot()
    check('boot after mark in the same boot: the mark as it was, the register read',
          (rr.kept_now(BOOTS), kept().get('value'), kept().get('boot_id')), (mark, '0x02000800', mark.get('boot_id')))
    # a mark a version before this left in this boot, with no name: named now, as it was otherwise
    chipset(0)
    with open(BOOTS, 'w', encoding='utf-8') as handle:
        json.dump({'boot': BOOT, 'before': BOOT - 86400}, handle)
    rr.main(['reset_reason.py', 'mark'])
    check("mark over this boot's mark left with no name: named, the boot before as it was",
          (rr.kept_now(BOOTS).get('boot_id') == KENV.get(rr.BOOT_ID), rr.kept_now(BOOTS).get('before')),
          (True, BOOT - 86400))
    # the same after ntpd stepped the clock an hour: kern.boottime is not the mark's, and the mark is this boot's
    for refused in (False, True):
        chipset(0)
        with open(BOOTS, 'w', encoding='utf-8') as handle:
            json.dump({'boot': BOOT - 3600, 'before': BOOT - 86400}, handle)
        setter = rr.kenv_set
        if refused:
            rr.kenv_set = lambda name, value: None
        rr.main(['reset_reason.py', 'mark'])
        rr.kenv_set = setter
        mark = rr.kept_now(BOOTS)
        check('the same once the clock was stepped, %s: this boot is not counted twice'
              % ('no name taken' if refused else 'named'),
              (mark.get('boot'), mark.get('before'), mark.get('boot_id') == KENV.get(rr.BOOT_ID), rr.BOOT_ID in KENV),
              (BOOT - 3600, BOOT - 86400, True, not refused))

    # nothing of this in a virtual machine
    chipset(0x00080800)
    rr.VM_GUEST = 'kvm'
    rr.main(['reset_reason.py', 'shutdown'])
    rr.main(['reset_reason.py', 'mark'])
    check('a virtual machine: shutdown and mark keep nothing', (os.path.exists(SHUTDOWN), os.path.exists(BOOTS)),
          (False, False))
finally:
    rr.VM_GUEST = 'none'
    rr.boot_time = lambda: BOOT

# ---------------------------------------------------------------- 1c. an AMD processor before family 17h (#454)

with open(DMESG, encoding='utf-8') as handle:
    ZEN = handle.read()
for family, cpu in ((0x15, 'CPU: AMD RX-421ND Radeon R5, 4C+5G (2096.11-MHz K8-class CPU)\n'
                           '  Origin="AuthenticAMD"  Id=0x660f01  Family=0x15  Model=0x60  Stepping=1\n'),
                    (0x16, 'CPU: AMD GX-412TC SOC (998.18-MHz K8-class CPU)\n'
                           '  Origin="AuthenticAMD"  Id=0x730f01  Family=0x16  Model=0x30  Stepping=1\n')):
    with open(DMESG, 'w', encoding='utf-8') as handle:
        handle.write(cpu)
    chipset(0x02080800)
    rr.at_boot()
    record = kept()
    with open(MEM, 'rb') as handle:
        register_after = handle.read()
    check('family %xh: a record that the cause is not readable on this CPU, nothing read' % family,
          (record.get('readable'), record.get('value'), record.get('bits'), record.get('watchdog'),
           record.get('note', '').startswith(rr.NOT_READABLE + ': '), record.get('read_by')),
          (False, None, [], None, True, 'os-watchdog'))
    check('family %xh: the register left alone, no line in the log' % family,
          (register_after, logged), ((0x02080800).to_bytes(4, 'little'), []))
    check('family %xh: the boot named and marked, as elsewhere' % family,
          (record.get('boot_id') == KENV.get(rr.BOOT_ID), rr.kept_now(BOOTS).get('boot_id') == KENV.get(rr.BOOT_ID)),
          (True, True))
    rr.boot_time = lambda: BOOT - 3600
    rr.at_boot()
    rr.boot_time = lambda: BOOT
    check('family %xh: boot again in the same boot, the clock stepped: the record as it was' % family, kept(), record)
    check('family %xh: older_amd' % family, rr.older_amd(), family)
rr.VM_GUEST = 'kvm'
chipset(0x02080800)
rr.at_boot()
check('family 15h in a virtual machine: nothing kept, as in any virtual machine', (os.path.exists(KEPT), rr.older_amd()),
      (False, None))
rr.VM_GUEST = 'none'
with open(DMESG, 'w', encoding='utf-8') as handle:
    handle.write(ZEN)
check('family 17h: older_amd is none, the register is read', rr.older_amd(), None)

# ---------------------------------------------------------------- 2. the coprocessor's watchdog

CONF = os.path.join(TOP, 'config.xml')
XGS = os.path.join(TOP, 'xgs-scripts')
os.environ.update({'WATCHDOG_CONF': CONF, 'WATCHDOG_XGS_SCRIPTS': XGS,
                   'WATCHDOG_PIDFILE': os.path.join(TOP, 'os-watchdog.pid'),
                   'WATCHDOG_PROJECT_PIDFILE': os.path.join(TOP, 'xgs-watchdogd.pid'), 'WATCHDOG_KEPT': KEPT})
st = load('status')


def config(xgs=None, watchdog=None):
    """A config.xml with os-xgs-npu's general section (xgs: its inner XML) and os-watchdog's."""
    with open(CONF, 'w', encoding='utf-8') as handle:
        handle.write('<?xml version="1.0"?>\n<opnsense>\n  <system>\n    <hostname>fw</hostname>\n  </system>\n'
                     '  <OPNsense>\n')
        if xgs is not None:
            handle.write('    <XGS version="1.0.0">\n      <general>\n        %s\n      </general>\n    </XGS>\n' % xgs)
        if watchdog is not None:
            handle.write('    <Watchdog version="1.0.0">\n      %s\n    </Watchdog>\n' % watchdog)
        handle.write('  </OPNsense>\n</opnsense>\n')


def xgs_installed(yes, show=None):
    """os-xgs-npu's fastpath.py there or not; show: what its "show" prints (None: nothing - one that does
    not answer)."""
    os.makedirs(XGS, exist_ok=True)
    path = os.path.join(XGS, 'fastpath.py')
    if yes:
        with open(path, 'w', encoding='utf-8') as handle:
            if show is not None:
                handle.write('print(%r)\n' % show)
    elif os.path.exists(path):
        os.remove(path)


xgs_installed(False)
config('<fastpath_restart>1</fastpath_restart>')
check('without os-xgs-npu: no line (null, null)', st.fastpath(), (None, None))
# fastpath.py that does not answer: the setting from config.xml as it reads it, the heartbeat unknown
xgs_installed(True)
config('<watchdog>1</watchdog>')
check('os-xgs-npu, page never saved: its default, 1', st.fastpath(), (1, None))
config(None)
check('os-xgs-npu, no XGS section: its default, 1', st.fastpath()[0], 1)
config('<fastpath_restart></fastpath_restart>')
check('os-xgs-npu, empty value: its default, 1', st.fastpath()[0], 1)
for value in (0, 1, 2, 5, 10):
    config('<watchdog>1</watchdog><fastpath_restart>%d</fastpath_restart>' % value)
    check('os-xgs-npu, fastpath_restart %d: shown as %d' % (value, value), st.fastpath()[0], value)
for raw in ('7', '\u00b2', ' 2x'):
    config('<fastpath_restart>%s</fastpath_restart>' % raw)
    check('os-xgs-npu, %r, not a choice: 0, as fastpath.py takes it' % raw, st.fastpath()[0], 0)
config(None, '<fastpath_restart>2</fastpath_restart>')
check("another section's element of the same name is not os-xgs-npu's", st.fastpath()[0], 1)
# fastpath.py's own show: its setting (an older os-xgs-npu's default 0 included) and whether it has a heartbeat
config('<fastpath_restart>2</fastpath_restart>')
xgs_installed(True, '{"heartbeat": null, "setting": 0, "now": "none"}')
check("fastpath.py's show: its own setting, and no heartbeat on this host", st.fastpath(), (0, False))
xgs_installed(True, '{"heartbeat": {"node": "dev.octep.0.heartbeat", "state": "alive"}, "setting": 5}')
check("fastpath.py's show: a heartbeat to watch", st.fastpath(), (5, True))
xgs_installed(True, '{"heartbeat": null, "setting": 3}')
check("fastpath.py's show with a setting that is not a choice: config.xml's, the heartbeat unknown", st.fastpath(),
      (2, None))
xgs_installed(True)

VOLT = os.path.join(ROOT, 'src', 'opnsense', 'mvc', 'app', 'views', 'OPNsense', 'Watchdog', 'index.volt')
with open(VOLT, encoding='utf-8') as handle:
    volt = handle.read()
for value, words in ((0, 'Say so, and nothing more'), (1, 'Take it up again, or restart'),
                     (2, 'Restart the appliance after 2 minutes'), (5, 'Restart the appliance after 5 minutes'),
                     (10, 'Restart the appliance after 10 minutes')):
    check('the page words choice %d as XGS: Settings does' % value,
          ('%d: "{{ lang._(\'%s\') }}"' % (value, words)) in volt, True)
check('the page links to XGS: Settings', 'href="/ui/xgs/settings"' in volt, True)
check('the page names the setting as XGS: Settings does, and not a "coprocessor watchdog" (that is its hardware '
      'watchdog, os-xgs-npu keeps it fed)', ("<strong>{{ lang._('When the fast path stops') }}</strong>" in volt,
                                             'Coprocessor watchdog' in volt), (True, False))
check('the page says when this host has no heartbeat for the setting',
      "data.fastpath_heartbeat === false" in volt and 'no fast-path heartbeat' in volt, True)

# the timer: none attached is "Apply loads its driver" until both drivers are loaded, and after that none this host has
real_run, real_loaded = st.run, st.loaded
for name, attached, present, want in (
        ('the AMD FCH\'s attached', 'amdsbwd', ('amdsbwd',), ('amdsbwd', False)),
        ('an Intel one attached, both drivers loaded', 'ichwd', ('amdsbwd', 'ichwd'), ('ichwd', False)),
        ('none, and no driver loaded yet', None, (), (None, False)),
        ('none, one driver loaded', None, ('amdsbwd',), (None, False)),
        ('none, with both drivers loaded', None, ('amdsbwd', 'ichwd'), (None, True))):
    st.run = lambda args: 'a timer' if attached and args[-1] == 'dev.%s.0.%%desc' % attached else ''
    st.loaded = lambda driver: driver in present
    found = st.timer()
    check('status.py, the timer: %s' % name, (found['driver'], found['looked']), want)
st.run, st.loaded = real_run, real_loaded
asked, real_call = [], subprocess.run
subprocess.run = lambda args, **_: asked.append(args) or subprocess.CompletedProcess(args, 0 if args[-1] == 'isa/ichwd' else 1)
check('status.py asks the kernel for a driver by its name there', (st.loaded('ichwd'), st.loaded('amdsbwd'), asked[0]),
      (True, False, ['/sbin/kldstat', '-q', '-m', 'isa/ichwd']))
subprocess.run = real_call
check('the page says that this host has no timer only then, and not that Apply loads its driver',
      '(data.timer.looked ? "{{ lang._(\'Not available on this host.\') }}" : "{{ lang._(\'Apply loads its driver\') }}")'
      in ' '.join(volt.split()), True)

# ---------------------------------------------------------------- 3. on by default
# A config.xml with no Watchdog section - a box that never saved the page - arms the timer: the
# model's default, and the decision of both scripts that read config.xml by element name. Only
# watchdog.sh's "status" runs here, which reads and never arms.

MODEL = os.path.join(ROOT, 'src', 'opnsense', 'mvc', 'app', 'models', 'OPNsense', 'Watchdog', 'Watchdog.xml')
model = ET.parse(MODEL).getroot()
check('Watchdog.xml: enabled defaults to 1', model.findtext('items/general/enabled/Default'), '1')
check('Watchdog.xml: timeout defaults to 128', model.findtext('items/general/timeout/Default'), '128')

SH = shutil.which('sh')
WATCHDOG_SH = os.path.join(SCRIPTS, 'watchdog.sh')


def saving(path, text, each=0.3):
    """A save of config.xml as OPNsense makes it: emptied, a part of the text a moment later, all of it at last."""
    def write():
        for part in (text[:len(text) // 2], text):
            time.sleep(each)
            with open(path, 'w', encoding='utf-8') as handle:
                handle.write(part)
    open(path, 'w', encoding='utf-8').close()
    thread = threading.Thread(target=write)
    thread.start()
    return thread


def sh_status():
    env = dict(os.environ, WATCHDOG_CONF=CONF, WATCHDOG_PIDFILE=os.path.join(TOP, 'os-watchdog.pid'),
               WATCHDOG_PROJECT=os.path.join(TOP, 'no-os-xgs-npu', 'watchdog.sh'))
    return subprocess.run([SH, WATCHDOG_SH, 'status'], capture_output=True, text=True, env=env,
                          timeout=30).stdout.strip()


xgs_installed(False)
held = subprocess.run(['pgrep', '-x', 'watchdogd'], capture_output=True, text=True).stdout.split()
if held:
    print('skip: a watchdogd runs here (pid %s): watchdog.sh says it holds the timer, not what the settings say'
          % held[0])
for name, xgs, ours, armed in (
        ('no Watchdog section', '<watchdog>1</watchdog>', None, True),
        ('a Watchdog section without enabled', None, '<general><timeout>128</timeout></general>', True),
        ("another plugin's enabled 0, no Watchdog section", '<enabled>0</enabled>', None, True),
        ('enabled 1', None, '<general><enabled>1</enabled><timeout>64</timeout></general>', True),
        ('enabled 0', None, '<general><enabled>0</enabled><timeout>128</timeout></general>', False)):
    config(xgs, ours)
    check('status.py, %s: %s' % (name, 'on' if armed else 'off'), st.setting('enabled', '1') == '1', armed)
    if not held:
        check('watchdog.sh, %s: %s' % (name, 'on' if armed else 'off'), sh_status(),
              'not armed (on in the settings)' if armed else 'not armed (off in the settings)')
# A save of config.xml: OPNsense empties it, builds the new text and then writes it. The settings are waited for;
# a file that stays without its end is taken as it stands after five seconds, one that is not there at once.
if not held:
    OFF = '<general><enabled>0</enabled><timeout>128</timeout></general>'
    config(None, OFF)
    with open(CONF, encoding='utf-8') as handle:
        whole = handle.read()
    save = saving(CONF, whole)
    check('watchdog.sh, off in a config.xml being saved: waited for, off', sh_status(), 'not armed (off in the settings)')
    save.join()
    with open(CONF, 'w', encoding='utf-8') as handle:
        handle.write(whole[:whole.index('</OPNsense>')])
    began = time.monotonic()
    check('watchdog.sh, off in a config.xml that stays without its end: off, as it stands there',
          sh_status(), 'not armed (off in the settings)')
    check('... after about five seconds', 4 < time.monotonic() - began < 20, True)
os.remove(CONF)
check('status.py, no config.xml at all: on', st.setting('enabled', '1') == '1', True)
if not held:
    began = time.monotonic()
    check('watchdog.sh, no config.xml at all: on', sh_status(), 'not armed (on in the settings)')
    check('... at once', time.monotonic() - began < 4, True)
config('<watchdog>1</watchdog>')
check('status.py, no Watchdog section: timeout 128', int(st.setting('timeout', '128')), 128)


def time_shown(project, asked):
    """The time status.py shows for a watchdogd started with -t <asked>: os-xgs-npu's, or this plugin's own."""
    kept = st.alive, st.run, st.PROJECT
    st.alive = lambda pidfile: 42 if pidfile == (st.PROJECT_PIDFILE if project else st.PIDFILE) else None
    st.run = lambda args: '/usr/sbin/watchdogd -t %d -s 1' % asked if args[0] == '/bin/ps' else ''
    st.PROJECT = __file__ if project else __file__ + '.none'
    said = io.StringIO()
    try:
        with contextlib.redirect_stdout(said):
            st.main()
    finally:
        st.alive, st.run, st.PROJECT = kept
    answer = json.loads(said.getvalue())
    return answer['held_by'], answer['timeout']


# os-xgs-npu asks for 136 s where its setting is 128, since its #1547: the page says the setting's time.
check('status.py, os-xgs-npu asks for 136 s: 128, as its setting has it', time_shown(True, 136), ('os-xgs-npu', 128))
check('status.py, an os-xgs-npu from before: 128', time_shown(True, 128), ('os-xgs-npu', 128))
check('status.py, this plugin\'s own watchdogd: the time it was started with', time_shown(False, 136), ('this plugin', 136))

# ---------------------------------------------------------------- 4. Intel: what ichwd said (fix-13, d6 a)
# Kernel messages as dmesg(8) printed them on OPNsense 26.7 in qemu - its q35 board's ICH9 TCO timer -
# in the test of 2026-10-29: a boot in which ichwd attached at 460 s and the timer was then let run out,
# so no shutdown follows, and the boot after it, whose ichwd found the timer's record at 44 s and which
# ended in an orderly shutdown. The buffer keeps the boots before, each after the boot tag. Each line as
# the kernel wrote it there, its uptime first; the boots are cut down to the lines read here.

TAG = '---<<BOOT>>---'
INTEL = '[1]   Origin="GenuineIntel"  Id=0x50657  Family=0x6  Model=0x55  Stepping=7'
ISA = '[1] isa0: <ISA bus> on isab0'
ATTACHED_THEN_RESET = '[460] ichwd0: <Intel ICH9 watchdog timer> on isa0'
ATTACH = '[44] ichwd0: <Intel ICH9 watchdog timer> on isa0'
TIMEOUT = '[44] ichwd0: resuming after hardware watchdog timeout'
UPTIME = '[434] Uptime: 7m14s'
# Not seen there, so written as the source prints them: an attach that failed after its line began, as
# newbus says it (sys/kern/subr_bus.c, device_attach()), with ichwd's reason (ichwd_clear_noreboot());
# and the line of a TCO v4 timer, whose I/O and memory the bus prints (sys/isa/isa_common.c,
# isa_print_child()) - its addresses made up
FAILED = ('[25] ichwd0: <Intel ICH9 watchdog timer> on isa0',
          '[25] ichwd0: ICH WDT present but disabled in BIOS or hardware',
          '[25] device_attach: ichwd0 attach returned 6')
V4 = '[31] ichwd0: <Intel Atom C3000 watchdog timer> at port 0x400-0x41f iomem 0xfd6e000c-0xfd6e000f on isa0'
LINE = 'ichwd0: resuming after hardware watchdog timeout'


def booted(*lines):
    """One boot as dmesg prints it: the boot tag, the processor, the ISA bus, then lines."""
    return TAG + '\n' + ''.join(line + '\n' for line in (INTEL, ISA) + lines)


RESET_BOOT = booted(ATTACHED_THEN_RESET)           # ichwd attached, then the timer ran out: no shutdown
NO_ICHWD_BOOT = booted(UPTIME)                     # a boot that never loaded ichwd
TIMEOUT_BOOT = booted(ATTACH, TIMEOUT, UPTIME)     # ichwd found the timer's record, then a shutdown
QUIET_BOOT = booted(ATTACH)                        # ichwd attached and found nothing
KMSG = os.path.join(TOP, 'dmesg.out')
INTEL_DMESG = os.path.join(TOP, 'dmesg-intel.boot')

check('ichwd_said: the timeout line', rr.ichwd_said(booted(ATTACH, TIMEOUT)), ('timeout', LINE))
check('ichwd_said: attached without it', rr.ichwd_said(QUIET_BOOT),
      ('nothing', 'ichwd0: <Intel ICH9 watchdog timer> on isa0'))
check('ichwd_said: a TCO v4 line, with its I/O and memory', rr.ichwd_said(booted(V4))[0], 'nothing')
check('ichwd_said: an attach that failed is none', rr.ichwd_said(booted(*FAILED)), (None, None))
check('ichwd_said: one that failed, then one that attached', rr.ichwd_said(booted(*FAILED + (ATTACH,)))[0],
      'nothing')
check('ichwd_said: no ichwd', rr.ichwd_said(NO_ICHWD_BOOT), (None, None))
check('ichwd_said: no message at all', rr.ichwd_said(None), (None, None))

check("boots: this boot's after the last tag, the boot before's between the last two",
      rr.boots(RESET_BOOT + TIMEOUT_BOOT + QUIET_BOOT, TAG), (TIMEOUT_BOOT[len(TAG):], QUIET_BOOT[len(TAG):], True))
check("boots: before a lone tag, only the end of the boot before", rr.boots('[460] older\n' + QUIET_BOOT, TAG),
      ('[460] older\n', QUIET_BOOT[len(TAG):], False))
check('boots: a tag after a line with no end', rr.boots('[434] Uptime: 7m14s' + QUIET_BOOT, TAG)[1],
      QUIET_BOOT[len(TAG):])
check('boots: no tag, nothing to tell this boot by', (rr.boots(QUIET_BOOT[len(TAG):], TAG),
                                                      rr.boots(QUIET_BOOT, '')), ((None, None, False),) * 2)


BEFORE, TWO_BACK = BOOT - 86400, BOOT - 2 * 86400     # kern.boottime of the boot before, and of the one before it


def intel(kmsg, earlier=None, dmesg_boot=None, guest='none', tag=TAG, mark=(BOOT, BEFORE)):
    """An Intel host: what dmesg prints (kmsg), the record kept before (earlier: the boot before's,
    unless it names another boot), dmesg.boot - as rc wrote it early in this boot, before the start
    hooks: by default kmsg without this boot's lines from ichwd - kern.vm_guest, kern.boot_tag, and
    the mark the start hook 07 left (mark: its boot and the boot before it names; by default this
    boot's, naming the boot before; None: no mark), as a version before the boots' names left it, with no
    names. No record of this boot yet, no line logged, the kernel's environment empty."""
    rr.DMESG, rr.KMSG, rr.VM_GUEST, rr.BOOT_TAG = INTEL_DMESG, KMSG, guest, tag
    KENV.clear()
    if dmesg_boot is None:
        head, _, this = kmsg.rpartition(TAG)
        dmesg_boot = head + _ + '\n'.join(line for line in this.split('\n') if 'ichwd' not in line)
    for path, text in ((KMSG, kmsg), (INTEL_DMESG, dmesg_boot)):
        with open(path, 'w', encoding='utf-8') as handle:
            handle.write(text)
    for path in (KEPT, BOOTS, SHUTDOWN):
        if os.path.exists(path):
            os.remove(path)
    os.makedirs(os.path.dirname(KEPT), exist_ok=True)
    if earlier is not None:
        with open(KEPT, 'w', encoding='utf-8') as handle:
            json.dump(dict({'boot': BEFORE, 'read_at': BEFORE + 20}, **earlier), handle)
    if mark is not None:
        with open(BOOTS, 'w', encoding='utf-8') as handle:
            json.dump({'boot': mark[0], 'before': mark[1]}, handle)
    del logged[:]


def fields(*names):
    record = kept()
    return tuple(record.get(name) for name in names)


def marked():
    """The mark of a boot as `boot` left it, by kern.boottime - its boot and the boot before it names -
    or None where there is none. Its names are mark_names()'."""
    if not os.path.exists(BOOTS):
        return None
    with open(BOOTS, encoding='utf-8') as handle:
        mark = json.load(handle)
    return {'boot': mark.get('boot'), 'before': mark.get('before')}


def mark_names():
    """The names a mark keeps: this boot's, and the boot before's."""
    mark = rr.kept_now(BOOTS)
    return mark.get('boot_id'), mark.get('before_id')


# ichwd's line, where ichwd attached in the boot before - as in the test of 2026-10-29
intel(RESET_BOOT + TIMEOUT_BOOT)
rr.after_driver()
check("ichwd's line, ichwd attached in the boot before: watchdog true, read by ichwd, no value",
      fields('watchdog', 'read_by', 'said', 'line', 'value', 'bits', 'boot'), (True, 'ichwd', 'timeout', LINE, None, [], BOOT))
check("ichwd's line: its line in the system log, naming ichwd", (len(said()), 'read by ichwd' in ''.join(said())),
      (1, True))

# a line that may be an earlier reset's: the boot before had no ichwd to clear the timer's record
intel(NO_ICHWD_BOOT + TIMEOUT_BOOT)
rr.after_driver()
check("ichwd's line, the boot before whole and without ichwd: watchdog null, no line in the log, its note says so",
      (fields('watchdog', 'said', 'note'), said()),
      ((None, 'timeout', 'ichwd did not attach in the boot before, so its line may be of an earlier reset'), []))

# the boot before's messages gone (a lone tag): its record says whether ichwd attached then - the record
# kept, where this boot's mark names its boot as the boot before; the last record kept may be older
ATTACHED = {'read_by': 'ichwd', 'said': 'nothing'}
UNTOLD = 'nothing kept tells whether ichwd attached in the boot before, so its line may be of an earlier reset'
NOT_SAID = "the boot before's record does not say that ichwd attached, so its line may be of an earlier reset"
for name, earlier, mark, want in (
        ("the record of the boot before says ichwd attached", ATTACHED, (BOOT, BEFORE), (True, None)),
        ("the record of the boot before says ichwd attached, kept 3 s from the boot its mark names",
         dict(ATTACHED, boot=BEFORE + 3), (BOOT, BEFORE), (True, None)),
        ("the record of the boot before says ichwd did not attach", {'read_by': 'ichwd', 'said': None}, (BOOT, BEFORE),
         (None, NOT_SAID)),
        ('no record of the boot before', None, (BOOT, BEFORE), (None, UNTOLD)),
        ("the record of the boot before is the chipset's, not ichwd's",
         {'read_by': 'os-watchdog', 'value': '0x00080800'}, (BOOT, BEFORE), (None, NOT_SAID)),
        # a boot that reached the start hook 07 and stopped before 10 kept no record: the last one kept is
        # two boots old, and its ichwd cleared nothing of the boot between
        ('the last record kept two boots old, its ichwd attached, the boot between kept none',
         dict(ATTACHED, boot=TWO_BACK), (BOOT, BEFORE), (None, UNTOLD)),
        ("the record kept 6 s from the boot the mark names: another boot's", dict(ATTACHED, boot=BEFORE - 6),
         (BOOT, BEFORE), (None, UNTOLD)),
        ('ichwd attached in the boot before, but this boot left no mark', ATTACHED, None, (None, UNTOLD)),
        ("a mark left by the boot before, not this boot: its boot before is not this boot's",
         dict(ATTACHED, boot=TWO_BACK), (BEFORE, TWO_BACK), (None, UNTOLD)),
        ('a mark that names no boot before (the first that left one)', ATTACHED, (BOOT, None), (None, UNTOLD))):
    intel('[434] end of an older boot\n' + TIMEOUT_BOOT, earlier, mark=mark)
    rr.after_driver()
    check("ichwd's line, the boot before's messages gone, %s: watchdog %s" % (name, json.dumps(want[0])),
          fields('watchdog', 'note'), want)

# attached without the line: false; and an earlier boot's line is not this boot's
intel(RESET_BOOT + QUIET_BOOT)
rr.after_driver()
check('ichwd attached and said nothing: watchdog false, no line in the log',
      (fields('watchdog', 'said', 'line'), said()), ((False, 'nothing', 'ichwd0: <Intel ICH9 watchdog timer> on isa0'), []))
intel(RESET_BOOT + TIMEOUT_BOOT + QUIET_BOOT)
rr.after_driver()
check("the boot before's line is not this boot's: false where this boot's ichwd said nothing",
      fields('watchdog', 'said'), (False, 'nothing'))
intel(RESET_BOOT + TIMEOUT_BOOT + NO_ICHWD_BOOT)
rr.after_driver()
check("the boot before's line is not this boot's: null where ichwd did not attach at this boot",
      (fields('watchdog', 'said', 'note'), said()), ((None, None, 'ichwd did not attach at this boot'), []))
intel(RESET_BOOT + booted(*FAILED))
rr.after_driver()
check('an attach that failed: watchdog null', fields('watchdog', 'said'), (None, None))
intel(TIMEOUT_BOOT[len(TAG):], dmesg_boot=INTEL + '\n')
rr.after_driver()
check("no boot tag in dmesg nor in dmesg.boot: null, this boot's start not there",
      fields('watchdog', 'note'), (None, "this boot's start is not in the kernel's messages"))
intel(RESET_BOOT + TIMEOUT_BOOT, tag='')
rr.after_driver()
check('kern.boot_tag empty: nothing tells this boot from the ones before, null', fields('watchdog', 'said'), (None, None))
# dmesg's buffer has turned over since this boot began (its tag gone); dmesg.boot, written early in it,
# holds the boot's start - with ichwd where the loader had loaded it, and without where it was loaded
# later, which what is left of the buffer cannot tell from a second attach: null
intel(TIMEOUT_BOOT[len(TAG) + 200:], dmesg_boot=RESET_BOOT + booted(ATTACH, TIMEOUT))
rr.after_driver()
check("dmesg without this boot's tag: dmesg.boot's, where the loader's ichwd said it", fields('watchdog', 'said'),
      (True, 'timeout'))
intel('[9000] em0: link state changed to UP\n' + QUIET_BOOT[len(TAG):].split(ISA + '\n')[1], dmesg_boot=RESET_BOOT + booted())
rr.after_driver()
check("dmesg without this boot's tag, dmesg.boot without ichwd: null, this boot's start not there",
      fields('watchdog', 'said', 'note'), (None, None, "this boot's start is not in the kernel's messages"))

# boot (the start hook 07) runs before watchdog.sh loads the driver, and keeps nothing on Intel - not
# even what an ichwd the loader loaded said: one reader a boot, ichwd, so that os-netreport sees one
# record a boot, final. The record of the boot before stays until then.
for name, kmsg in (('ichwd not attached yet', RESET_BOOT + booted()),
                   ('ichwd attached already, the loader loaded it', RESET_BOOT + TIMEOUT_BOOT)):
    intel(kmsg, {'read_by': 'ichwd', 'said': 'nothing', 'watchdog': False})
    rr.at_boot()
    check('boot on Intel, %s: nothing kept, the record of the boot before as it was' % name, fields('boot', 'said'),
          (BOOT - 86400, 'nothing'))
# what boot leaves on Intel is the mark that this boot reached the start hook 07, naming the boot before it
# that did - the mark's own boot until then - apart from the record; once a boot
intel(RESET_BOOT + booted(), dict(ATTACHED, watchdog=False), mark=(BEFORE, TWO_BACK))
rr.at_boot()
check('boot on Intel: the mark of this boot, naming the boot before by its mark; the record as it was',
      (marked(), fields('boot', 'said')), ({'boot': BOOT, 'before': BEFORE}, (BEFORE, 'nothing')))
rr.at_boot()
check('boot again in the same boot (an installer, after the hook): the mark as it was', marked(),
      {'boot': BOOT, 'before': BEFORE})
intel(RESET_BOOT + booted(), mark=None)
rr.at_boot()
check('boot on Intel, no mark yet: this boot, no boot before named, no record', (marked(), os.path.exists(KEPT)),
      ({'boot': BOOT, 'before': None}, False))
intel(RESET_BOOT + booted(), {'read_by': 'ichwd', 'said': 'nothing', 'watchdog': False})
with open(KMSG, 'a', encoding='utf-8') as handle:
    handle.write(ATTACH + '\n' + TIMEOUT + '\n')
rr.after_driver()
check('ichwd, once watchdog.sh loaded the driver: this boot kept, true', fields('boot', 'watchdog'), (BOOT, True))
first = kept()
with open(KMSG, 'w', encoding='utf-8') as handle:
    handle.write(TIMEOUT_BOOT[len(TAG):])
rr.after_driver()
check('ichwd again in the same boot: the record kept first stays', kept(), first)


# Boot after boot by the start hooks, kern.boottime as each boot has it: a boot that reached the start hook 07
# and stopped before 10 kept no record, so where the boot after it has lost the messages of the boots before
# (a board that clears its memory as it starts), the record kept two boots back is not taken for the boot
# before's - null; where that boot reached 10, its record is the boot before's - true
def hooks(boot, kmsg, to_10=True, step=0, orderly=False, root=None):
    """One boot of an Intel host by its start hooks: 07 runs boot, and 10 ichwd unless the boot stopped
    before it; kmsg, what dmesg prints by then. step: what ntpd moved the clock by between 07 and 10,
    and so kern.boottime; orderly: the boot ends in order, by the stop hook 24 (shutdown); root: the root
    file system it started from."""
    rr.boot_time = lambda: boot
    KENV.clear()
    if root:
        KENV[rr.ROOT] = root
    with open(KMSG, 'w', encoding='utf-8') as handle:
        handle.write(kmsg)
    rr.at_boot()
    rr.boot_time = lambda: boot + step
    if to_10:
        rr.after_driver()
    if orderly:
        rr.at_shutdown()


LOST = '[434] end of an older boot\n'          # what the buffer kept of the boots before this one
outcome = {}
try:
    for stopped in (True, False):
        intel(QUIET_BOOT, mark=None)
        hooks(TWO_BACK, QUIET_BOOT)
        hooks(BEFORE, LOST + QUIET_BOOT, to_10=not stopped)
        hooks(BOOT, LOST + TIMEOUT_BOOT)
        outcome[stopped] = fields('boot', 'watchdog', 'note') + (marked(),)
finally:
    rr.boot_time = lambda: BOOT
check('the start hooks, the boot before stopped between 07 and 10, the messages gone: null, nothing kept tells',
      outcome[True], (BOOT, None, UNTOLD, {'boot': BOOT, 'before': BEFORE}))
check('the start hooks, the boot before through 10, the messages gone: true, by its record',
      outcome[False], (BOOT, True, None, {'boot': BOOT, 'before': BEFORE}))

# a snapshot started for the first time holds the mark and the record of the boot it was made in, the last one
# known there: its record is taken for the boot before's, as in the same system started again - true
try:
    for root in ('zfs:zroot/ROOT/snapshot', 'zfs:zroot/ROOT/default'):
        intel(QUIET_BOOT, mark=None)
        hooks(BEFORE, QUIET_BOOT, root='zfs:zroot/ROOT/default')
        hooks(BOOT, LOST + TIMEOUT_BOOT, root=root)
        check('the start hooks, a boot from %s, the messages gone' % root,
              fields('boot', 'watchdog', 'note') + (marked(),), (BOOT, True, None, {'boot': BOOT, 'before': BEFORE}))
    # the plugin updated, by a version that named no boot, in a boot whose clock was stepped after its hooks
    intel(QUIET_BOOT, dict(ATTACHED, boot=BEFORE - 3600), mark=(BEFORE - 3600, TWO_BACK))
    rr.boot_time = lambda: BEFORE
    KENV.clear()
    rr.at_install()
    hooks(BOOT, LOST + TIMEOUT_BOOT)
    check('the first boot after an update made once the clock was stepped, the messages gone: true, by its record',
          fields('boot', 'watchdog', 'note') + (marked(),), (BOOT, True, None, {'boot': BOOT, 'before': BEFORE - 3600}))
finally:
    rr.boot_time = lambda: BOOT

# the same with ntpd stepping the clock back an hour between 07 and 10 in every boot: kern.boottime at 10
# is not the mark's, and by it the boot before's record was not found (null); by the
# boots' names it is - and ichwd's record of this boot carries whether the boot before ended in order
try:
    for ended in (True, False):
        intel(QUIET_BOOT, mark=None)
        hooks(TWO_BACK, QUIET_BOOT, step=-3600, orderly=True)
        hooks(BEFORE, LOST + QUIET_BOOT, step=-3600, orderly=ended)
        before_name = rr.kept_now(BOOTS).get('boot_id')
        hooks(BOOT, LOST + TIMEOUT_BOOT, step=-3600)
        check('the start hooks, the clock stepped back between 07 and 10, the boot before %s: true by the names, '
              'orderly %s' % ('ended in order' if ended else 'reached no stop hook 24', json.dumps(ended)),
              fields('boot', 'watchdog', 'note', 'orderly') + (mark_names()[1] == before_name,),
              (BOOT - 3600, True, None, ended, True))
    # a record with another boot's name is not the boot before's, though its kern.boottime is the mark's
    intel('[434] end of an older boot\n' + TIMEOUT_BOOT, dict(ATTACHED, boot_id='00000000000000aa'), mark=None)
    with open(BOOTS, 'w', encoding='utf-8') as handle:
        json.dump({'boot': BOOT, 'boot_id': '00000000000000cc', 'before': BEFORE, 'before_id': '00000000000000bb',
                   'orderly': None}, handle)
    KENV[rr.BOOT_ID] = '00000000000000cc'
    rr.after_driver()
    check("ichwd's line, the record kept names another boot than the boot before, at the mark's kern.boottime: null",
          fields('watchdog', 'note', 'boot_id'), (None, UNTOLD, '00000000000000cc'))
finally:
    rr.boot_time = lambda: BOOT

# nothing in a virtual machine, as on AMD; nothing for ichwd to say on AMD
intel(RESET_BOOT + TIMEOUT_BOOT, guest='kvm', mark=None)
rr.at_boot()
rr.after_driver()
check('a virtual machine: neither boot nor ichwd keeps a record, nor a mark', (os.path.exists(KEPT), marked()),
      (False, None))
intel(RESET_BOOT + TIMEOUT_BOOT, {'read_by': 'os-watchdog', 'value': '0x00080800'},
      dmesg_boot='CPU: AMD Ryzen Embedded\n  Origin="AuthenticAMD"  Id=0x810f81  Family=0x17  Model=0x18\n', mark=None)
rr.after_driver()
check("an AMD host: ichwd leaves the chipset's record alone, and leaves no mark", fields('read_by', 'value', 'boot')
      + (marked(),), ('os-watchdog', '0x00080800', BOOT - 86400, None))

# the page shows ichwd's record where it is read: on Intel, not in a virtual machine
# - on Intel only where ichwd speaks: it attached at this boot (the timer's driver), or the record kept says
#   what it said; nowhere else on Intel (a chipset ichwd does not know, or nothing that loads it)
SPOKE = {'read_by': 'ichwd', 'said': 'nothing'}
for name, dmesg_boot, guest, driver, record, want in (
        ('Intel, ichwd attached', booted(), 'none', 'ichwd', None, True),
        ('Intel, ichwd not attached, its word kept', booted(), 'none', None, SPOKE, True),
        ('Intel, ichwd not attached, nothing it said', booted(), 'none', None, {'read_by': 'ichwd', 'said': None}, False),
        ('Intel, ichwd not attached, no record', booted(), 'none', None, None, False),
        ('Intel, another timer', booted(), 'none', 'amdsbwd', None, False),
        ('Intel in a virtual machine, ichwd attached', booted(), 'kvm', 'ichwd', SPOKE, False),
        ('AMD family 17h', 'Origin="AuthenticAMD"  Id=0x810f81  Family=0x17\n', 'none', 'amdsbwd', None, True),
        ('AMD family 16h', 'Origin="AuthenticAMD"  Id=0x730f01  Family=0x16\n', 'none', None, None, False)):
    with open(INTEL_DMESG, 'w', encoding='utf-8') as handle:
        handle.write(dmesg_boot)
    st.reset_reason.DMESG, st.reset_reason.VM_GUEST = INTEL_DMESG, guest
    check('status.py, %s: reset_supported %s' % (name, want), st.reset_supported(driver, record), want)
# where reset_supported is false for an AMD processor before family 17h, the page is told why: the cause is
# not readable on this CPU - not on Intel, family 17h, or in a virtual machine
for name, dmesg_boot, guest, want in (
        ('AMD family 15h', 'Origin="AuthenticAMD"  Id=0x660f01  Family=0x15\n', 'none', True),
        ('AMD family 16h', 'Origin="AuthenticAMD"  Id=0x730f01  Family=0x16\n', 'none', True),
        ('AMD family 15h in a virtual machine', 'Origin="AuthenticAMD"  Id=0x660f01  Family=0x15\n', 'kvm', False),
        ('AMD family 17h', 'Origin="AuthenticAMD"  Id=0x810f81  Family=0x17\n', 'none', False),
        ('Intel', booted(), 'none', False)):
    with open(INTEL_DMESG, 'w', encoding='utf-8') as handle:
        handle.write(dmesg_boot)
    st.reset_reason.DMESG, st.reset_reason.VM_GUEST = INTEL_DMESG, guest
    note = st.reset_not_readable()
    check('status.py, %s: reset_not_readable %s' % (name, 'says so' if want else 'none'),
          bool(note) and note.startswith('cause not readable on this CPU'), want)
st.reset_reason.VM_GUEST = 'none'

with open(VOLT, encoding='utf-8') as handle:
    volt = handle.read()
ichwd_branch = volt[volt.find("if (r && r.read_by === 'ichwd')"):volt.find('if (!r || !r.value)')]
check("the page: on Intel the record's watchdog field rules - a warning only where it is true",
      "if (r.watchdog === true) { return {cls: 'warn', what: \"{{ lang._('hardware watchdog') }}\"}; }" in ichwd_branch,
      True)
check("the page: ichwd's timeout with the field null, 'maybe an earlier watchdog reset', not a warning",
      "if (r.said === 'timeout') { return {cls: '', what: \"{{ lang._('maybe an earlier watchdog reset') }}\"}; }"
      in ichwd_branch, True)
check("the page: attached without a timeout, 'no watchdog timeout seen'",
      "if (r.said === 'nothing') { return {cls: '', what: \"{{ lang._('no watchdog timeout seen') }}\"}; }"
      in ichwd_branch, True)
check("the page: on AMD, bit 25 with the field null is 'maybe an earlier watchdog reset'; true or a record "
      "without the field, 'hardware watchdog'",
      "return r.watchdog === null ? {cls: '', what: \"{{ lang._('maybe an earlier watchdog reset') }}\"}" in volt, True)
check("the page: the old wording 'not the hardware watchdog' is gone", "not the hardware watchdog" in volt, False)
check("the page: ichwd's line as the value read, its cause as a row, and nothing read said so",
      ("ichwd && reset.line ? reset.line" in volt, "if (ichwd && reset.said === 'timeout')" in volt,
       "ichwd && !reset.said ? \"{{ lang._('Nothing was read from ichwd at this boot.') }}\"" in volt),
      (True, True, True))
# ichwd's attach line has its description in <>, and OPNsense's API hands the page's own session its JSON
# escaped (&lt; and &gt;): the value read goes through the page's plain(), as the cards' text does
raw = re.findall(r"\$\('#wd-raw'\)\.text\((.*)\);", volt)
check("the page: the value read through plain(), so ichwd's line shows as the kernel printed it", raw,
      ["plain(reset && reset.value ? reset.value : ichwd && reset.line ? reset.line : '-')"])
check('the page says where the record is read: AMD, Intel where ichwd speaks, not in a virtual machine',
      "On Intel: only whether the hardware watchdog caused it, as ichwd says when it attaches - where ichwd knows the "
      "chipset and this plugin arms the timer, so the setting is on and neither os-xgs-npu nor another watchdogd holds "
      "the timer. Not in a virtual machine." in volt, True)
# a software reset (bits 17-20) is "a reboot" where the boot before ended in order or that cannot be told, and
# "a restart without an orderly shutdown" where it did not (#701)
check('the page: a software reset without an orderly shutdown is said so, a warning; a reboot otherwise',
      "return r.orderly === false ? {cls: 'warn', what: \"{{ lang._('a restart without an orderly shutdown') }}\"}\n"
      "                                           : {cls: 'ok', what: \"{{ lang._('a reboot') }}\"};" in volt, True)
check('the page: the software reset bits still read after the hardware ones',
      0 < volt.find('if (has([24, 29]))') < volt.find('if (has([17, 18, 19, 20]))'), True)
# an AMD processor before family 17h: the card and the row say the cause is not readable on this CPU (#454)
check('the page: "cause not readable on this CPU" on the card, where status.py says so',
      ("const unreadable = !supported && !!data.reset_not_readable;" in volt,
       "unreadable ? {cls: '', what: \"{{ lang._('cause not readable on this CPU') }}\"}" in volt), (True, True))
check('the page: the row says why, before "Not available on this host."',
      0 < volt.find("unreadable ? \"{{ lang._('The cause is not readable on this CPU: this plugin reads the record of "
                    "the chipset only on AMD processors of family 17h or later.') }}\"")
      < volt.find("!supported ? \"{{ lang._('Not available on this host.') }}\""), True)
with open(os.path.join(ROOT, 'src', 'opnsense', 'scripts', 'watchdog', 'i18n', 'ui', 'source.json'),
          encoding='utf-8') as handle:
    catalogue = json.load(handle)
check('the new strings are in the catalogue for translation',
      [text in catalogue for text in ('a restart without an orderly shutdown', 'cause not readable on this CPU',
                                      'The cause is not readable on this CPU: this plugin reads the record of the '
                                      'chipset only on AMD processors of family 17h or later.')], [True] * 3)

# the line of an orderly shutdown: written by the stop hook 24, after the timer is disarmed (#701)
HOOK24 = os.path.join(ROOT, 'src', 'etc', 'rc.syshook.d', 'stop', '24-watchdog')
with open(HOOK24, encoding='utf-8') as handle:
    hook = handle.read()
check('stop/24: reset_reason.py shutdown after watchdog.sh stop',
      0 <= hook.find('/bin/sh "${SCRIPT}" stop') < hook.find('"${R}" shutdown') and
      'R=/usr/local/opnsense/scripts/watchdog/reset_reason.py' in hook, True)
for installer in (('install', 'install.sh'), ('pkg', 'post-install.sh')):
    with open(os.path.join(ROOT, *installer), encoding='utf-8') as handle:
        text = handle.read()
    check('%s: reset_reason.py boot where kept says that no record of this boot is there' % '/'.join(installer),
          bool(re.search(r'\n/usr/local/opnsense/scripts/watchdog/reset_reason\.py kept[^\n|]*\|\|\n\s+/usr/local/opnsense/'
                         r'scripts/watchdog/reset_reason\.py boot', text)), True)
    check('%s: no record is taken for this boot\'s because it is there' % '/'.join(installer),
          re.findall(r'-[ef] /var/db/os-watchdog/reset-reason\.json', text), [])
    check('%s: reset_reason.py mark at every install, after boot and before watchdog.sh start' % '/'.join(installer),
          0 <= text.find('reset_reason.py boot') < text.find('reset_reason.py mark')
          < text.find('watchdog.sh start'), True)

# ichwd's word is read after watchdog.sh loads the driver: by the start hook 10 at every boot, and by
# both installers where none of this boot is kept, as they read the chipset's
HOOK10 = os.path.join(ROOT, 'src', 'etc', 'rc.syshook.d', 'start', '10-watchdog')
with open(HOOK10, encoding='utf-8') as handle:
    hook = handle.read()
check('start/10: reset_reason.py ichwd after watchdog.sh start',
      0 <= hook.find('/bin/sh "${SCRIPT}" start') < hook.find('"${R}" ichwd') and
      'R=/usr/local/opnsense/scripts/watchdog/reset_reason.py' in hook, True)
AFTER_START = re.compile(r'watchdog\.sh start[^\n]*\n(?:#[^\n]*\n)*/usr/local/opnsense/scripts/watchdog/reset_reason\.py '
                         r'kept[^\n]*\|\|\n\s+/usr/local/opnsense/scripts/watchdog/reset_reason\.py ichwd')
for installer in (('install', 'install.sh'), ('pkg', 'post-install.sh')):
    with open(os.path.join(ROOT, *installer), encoding='utf-8') as handle:
        check('%s: reset_reason.py ichwd after watchdog.sh start, where none of this boot is kept' % '/'.join(installer),
              bool(AFTER_START.search(handle.read())), True)

# a record of an earlier boot (#39): an uninstall leaves it, and the next installation took it for this boot's
EARLIER = {'boot': BOOT - 900000, 'boot_id': 'a' * 16, 'value': '0x00080800', 'bits': [], 'read_by': 'os-watchdog',
           'watchdog': False}
for name, record, boot, this, want in (
        ('none kept', {}, BOOT, 'b' * 16, False),
        ('nothing that is a record', None, BOOT, 'b' * 16, False),
        ('this boot\'s, by its name', dict(EARLIER, boot=BOOT, boot_id='b' * 16), BOOT, 'b' * 16, True),
        ('this boot\'s, its clock stepped since', dict(EARLIER, boot=BOOT - 14400, boot_id='b' * 16), BOOT, 'b' * 16, True),
        ('an earlier boot\'s, by its name', EARLIER, BOOT, 'b' * 16, False),
        ('an earlier boot\'s, whose clock said the same', dict(EARLIER, boot=BOOT), BOOT, 'b' * 16, False),
        ('an earlier boot\'s, in a boot with no name: the plugin was not there when it started', EARLIER, BOOT, None, False),
        ('from before boots had a name', dict(EARLIER, boot_id=None), BOOT, 'b' * 16, True)):
    check('stands(): %s' % name, rr.stands(record, boot, this), want)

rr.DMESG, rr.VM_GUEST = DMESG, 'none'          # an AMD processor again, whose chipset keeps the record
chipset(0x00080800)
check('kept: no record, the cause is to be read', rr.main(['reset_reason.py', 'kept']), 1)
with open(KEPT, 'w', encoding='utf-8') as handle:
    json.dump(EARLIER, handle)
check('kept: the record an earlier installation left, the cause is to be read', rr.main(['reset_reason.py', 'kept']), 1)
register(0x02000800)
rr.main(['reset_reason.py', 'boot'])
check('then boot: this boot\'s record in its place', (kept()['boot'], kept()['value'], kept()['watchdog']),
      (BOOT, '0x02000800', True))
check('kept: this boot\'s record, left alone by an update', rr.main(['reset_reason.py', 'kept']), 0)
rr.boot_time = lambda: BOOT + 14400
check('kept: the same after a step of the clock', rr.main(['reset_reason.py', 'kept']), 0)
rr.boot_time = lambda: BOOT

st.KEPT, was = KEPT, st.KEPT
st.reset_reason.boot_time, st.reset_reason.kenv_get = (lambda: BOOT), KENV.get
check('status.py, this boot\'s record: shown', (st.reset() or {}).get('value'), '0x02000800')
with open(KEPT, 'w', encoding='utf-8') as handle:
    json.dump(EARLIER, handle)
check('status.py, an earlier boot\'s record: not shown as the last restart', st.reset(), None)
with open(KEPT, 'w', encoding='utf-8') as handle:
    handle.write('[]')
check('status.py, no record in the file: none', st.reset(), None)
st.KEPT = was

shutil.rmtree(TOP, ignore_errors=True)
print('%d failure(s)' % failures)
sys.exit(1 if failures else 0)
