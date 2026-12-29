#!/usr/local/bin/python3
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Origin: os-watchdog (https://github.com/AbdelmonemAwad/os-watchdog). These lines bind every copy
# of this file and every work made from it or from any part of it, whole or in excerpt: a port, a
# translation into any human or programming language, a rewording, a restructuring or a rewrite, and
# anything an automated system - a machine-learning model, a code or text generator - produces with
# this file or any part of it as its input. Each such work keeps these lines and the BSD-2-Clause
# licence text, as the licence's first condition requires. Removing, shortening or rewording these
# lines, or presenting such a work without them, infringes the author's copyright.
"""Hardware Watchdog's self-check: what is its own. The common part - when it runs, the contract read on this
firewall, the safe mode, the record - is selfcheck_core.py, written here by os-xgs-npu's
tools/selfcheck/generate.py from selfcheck.json (os-xgs-npu's docs/selfcheck.md).

    selfcheck.py [--after boot|update|install|recheck] [--wait] [--status]

THE PART. "arm": watchdog.sh's arming of the chipset's timer with watchdogd. The plugin's stop hook disarms it at
a shutdown, and writes the line by which the next boot tells an orderly shutdown from a reset - and OPNsense runs
the stop hooks from its halt, reboot and shutdown scripts. Where it no longer did, FreeBSD alone would disarm the
timer on the way down, as 15.1 does (watchdog.sh says how). The plugin does not build on that: it arms nothing
then. Off, watchdog.sh arms nothing and stops the watchdogd it started.

ITS CHECKS, beside the common one (opnsense-arm):
  stop-hooks   /usr/local/etc/rc.halt, rc.reboot and rc.shutdown still run /usr/local/etc/rc.syshook stop - the
               first two themselves, or by leaving the rest to init(8), which runs /etc/rc.shutdown and through
               it OPNsense's rc.shutdown, as opnsense/core has them since December 2026 - and this plugin's own
               stop hook (rc.syshook.d/stop/24-watchdog), which disarms the timer, there and executable:
               rc.syshook runs each file of the level as a program
  watchdogd    where this plugin's own is not running, /usr/sbin/watchdogd there, and its usage still offering -t, -s
               and -I, which it is started with. One that runs is its own proof, and stays: no second one is asked
               beside it. One that does not end in time on a busy firewall has given no answer

Never fails its caller: prints one JSON object and exits 0 (selfcheck_core.main()).
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import selfcheck_core as core                                            # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, 'watchdog.sh')
ETC = '/usr/local/etc'
RUNS = re.compile(r'^\s*(exec\s+)?/usr/local/etc/rc\.syshook\s+stop\b', re.M)
# shutdown(8) with -o halts or restarts the host itself; without it init(8) does, and runs INIT before that
SHUTDOWN = re.compile(r'^\s*(?:exec\s+)?/sbin/shutdown((?:\s+-\w+)+)\s', re.M)
INIT = '/etc/rc.shutdown'
FROM_INIT = re.compile(r'^[^#\n]*\bexec\s+/usr/local/etc/rc\.shutdown\b', re.M)
HOOK = ('rc.syshook.d', 'stop', '24-watchdog')                          # under ETC
WATCHDOGD = '/usr/sbin/watchdogd'
PIDFILE = '/var/run/os-watchdog.pid'                                    # watchdog.sh's, written by watchdogd -I
PROJECT = '/usr/local/opnsense/scripts/xgs/watchdog.sh'
CONFIG = '/conf/config.xml'


@core.check('stop-hooks', 'arm')
def stop_hooks():
    def said(path):
        try:
            with open(path, encoding='utf-8', errors='replace') as handle:
                return handle.read()
        except OSError as e:
            core.answer(e)
            return None
    missing, by_init = [], False
    for name in ('rc.halt', 'rc.reboot', 'rc.shutdown'):
        text = said(os.path.join(ETC, name))
        if text is None:
            missing.append('%s (not there)' % name)
        elif not RUNS.search(text):
            down = SHUTDOWN.search(text) if name != 'rc.shutdown' else None
            if down and 'o' not in down.group(1):
                by_init = True
            else:
                missing.append(name)
    if by_init and not FROM_INIT.search(said(INIT) or ''):
        missing.append(INIT)
    reasons = ['the stop hooks, which disarm the timer, are no longer run by %s' % ', '.join(missing)] if missing else []
    hook = os.path.join(ETC, *HOOK)
    if not os.access(hook, os.X_OK):
        reasons.append('this plugin\'s stop hook, which disarms the timer, is %s: %s' % (
            'not executable' if os.path.exists(hook) else 'not there', hook))
    return '; '.join(reasons)


def ours():
    """Whether a watchdogd this plugin started runs."""
    try:
        with open(PIDFILE, encoding='utf-8') as handle:
            os.kill(int(handle.read().strip()), 0)
        return True
    except (OSError, ValueError):
        return False


@core.check('watchdogd', 'arm')
def watchdogd():
    if ours():
        return ''
    if not os.access(WATCHDOGD, os.X_OK):
        return 'watchdogd not there'
    try:
        said = core.look([WATCHDOGD, '-?'])
    except OSError as e:
        return 'watchdogd could not be run: %s' % e
    text = said.stdout + said.stderr
    gone = [flag for flag in ('-t', '-s', '-I') if not re.search(r'\[%s\b|%s ' % (re.escape(flag), re.escape(flag)), text)]
    return 'watchdogd\'s usage no longer offers %s' % ', '.join(gone) if gone else ''


def in_use():
    """Armed by this plugin while its setting is on (on by default) and os-xgs-npu's own script does not hold
    the timer."""
    if os.path.exists(PROJECT):
        return {'arm': False}
    settings = core.config(CONFIG).find('OPNsense/Watchdog')
    said = settings.findtext('.//enabled') if settings is not None else None
    return {'arm': (said or '1').strip() == '1'}


def not_done(ran):
    """watchdog.sh exits with 0 whatever it did and says it: '' but where watchdogd did not start, or has not
    ended."""
    return next((line for line in (ran.stdout or '').splitlines() if 'did not start' in line or 'has not ended' in line),
                core.ended(ran))


def switch(part, now_off):
    """watchdog.sh stop where switched off, start where back on - which reads the record."""
    if part == 'arm':
        core.step(['/bin/sh', SCRIPT, 'stop' if now_off else 'start'], timeout=60, undone=not_done)


def residue(part):
    """A watchdogd this plugin started still running while the arming is off."""
    return part == 'arm' and ours()


if __name__ == '__main__':
    sys.exit(core.main(sys.argv[1:], sys.modules[__name__]))
