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
"""Hardware Watchdog's own self-check (src/opnsense/scripts/watchdog/selfcheck.py) and what its safe mode
switches off, with stand-ins and no OPNsense; the common part is tools/test-selfcheck-core.py's.

  - stop-hooks on OPNsense 26.7's rc.halt, rc.reboot and rc.shutdown (their lines as opnsense/core 26.7 has
    them), passing; one that no longer runs the stop hooks, or is gone, failing; the plugin's own stop hook
    not there, or not executable, failing;
  - watchdogd: a stand-in printing FreeBSD's usage passes, one without -I fails, none there fails; one that does not
    end in time or is not started has given no answer; while the plugin's own runs, none is asked;
  - in use while on and os-xgs-npu's script does not hold the timer; switch() stops and starts watchdog.sh, and
    what did not start or has not ended is not done;
  - watchdog.sh start arms nothing while the arming is off, and says why;
  - watchdog.sh stop, with a process standing in for watchdogd: one that ends is disarmed and its pid file goes; one
    that does not end in 5 seconds is said to hold the timer still and keeps its pid file, and a restart leaves it.

    python3 tools/test-selfcheck.py
"""
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, 'src', 'opnsense', 'scripts', 'watchdog')
sys.path.insert(0, SCRIPTS)
import selfcheck                                                         # noqa: E402
import selfcheck_core as core                                            # noqa: E402

FAILED = []
WORK = tempfile.mkdtemp(prefix='watchdog-selfcheck-')


def ok(cond, what):
    print('%s %s' % ('ok  ' if cond else 'FAIL', what))
    if not cond:
        FAILED.append(what)


# opnsense/core 26.7's src/etc/rc.halt, rc.reboot and rc.shutdown, their first lines
CORE = {'rc.halt': '#!/bin/sh\n\n# shutdown syshook / plugin scripts\n/usr/local/etc/rc.syshook stop\n\n/sbin/shutdown -op now\n',
        'rc.reboot': '#!/bin/sh\n\n/usr/local/etc/rc.syshook stop\n\n/sbin/shutdown -r now\n',
        'rc.shutdown': '#!/bin/sh\n\n# shutdown syshook / plugin scripts\nexec /usr/local/etc/rc.syshook stop\n'}
selfcheck.ETC = WORK
for name, text in CORE.items():
    open(os.path.join(WORK, name), 'w').write(text)
hook = os.path.join(WORK, 'rc.syshook.d', 'stop', '24-watchdog')
ok('stop hook' in selfcheck.stop_hooks() and 'not there' in selfcheck.stop_hooks(),
   'the plugin\'s own stop hook not there fails: nothing of the plugin would disarm the timer')
os.makedirs(os.path.dirname(hook))
shutil.copy(os.path.join(ROOT, 'src', 'etc', 'rc.syshook.d', 'stop', '24-watchdog'), hook)
os.chmod(hook, 0o644)
ok('not executable' in selfcheck.stop_hooks(),
   'there but not executable fails: rc.syshook runs each hook as a program')
os.chmod(hook, 0o755)
ok(selfcheck.stop_hooks() == '', 'OPNsense 26.7\'s halt, reboot and shutdown run the stop hooks, and the plugin\'s is there')
open(os.path.join(WORK, 'rc.reboot'), 'w').write('#!/bin/sh\n/sbin/shutdown -or now\n')
ok('rc.reboot' in selfcheck.stop_hooks(), 'a reboot that no longer runs them fails: nothing of the plugin would disarm it')
selfcheck.INIT = os.path.join(WORK, 'init.shutdown')
HOOKED = '#!/bin/sh\nif [ -f /usr/local/etc/rc.shutdown ]; then exec /usr/local/etc/rc.shutdown; fi\n#!/bin/sh\n'
open(selfcheck.INIT, 'w').write(HOOKED)
for name, how in (('rc.halt', '-p'), ('rc.reboot', '-r')):
    open(os.path.join(WORK, name), 'w').write(
        '#!/bin/sh\n\necho "Performing it"\n/sbin/shutdown %s now || exit ${?}\n\nwhile :; do sleep 1; done\n' % how)
ok(selfcheck.stop_hooks() == '', 'as opnsense/core has them since December 2026, init runs the stop hooks: passes')
open(selfcheck.INIT, 'w').write(HOOKED.replace('if [', '# if ['))
ok(selfcheck.INIT in selfcheck.stop_hooks(), 'where init\'s rc.shutdown does not run OPNsense\'s, it fails')
open(selfcheck.INIT, 'w').write(HOOKED)
open(os.path.join(WORK, 'rc.shutdown'), 'w').write('#!/bin/sh\n')
ok('rc.shutdown' in selfcheck.stop_hooks(), 'and where OPNsense\'s rc.shutdown no longer runs them')
open(os.path.join(WORK, 'rc.shutdown'), 'w').write(CORE['rc.shutdown'])
os.remove(os.path.join(WORK, 'rc.halt'))
ok('rc.halt (not there)' in selfcheck.stop_hooks(), 'one gone fails')

usage = os.path.join(WORK, 'watchdogd')
with open(usage, 'w') as h:
    h.write('#!/bin/sh\necho "usage: watchdogd [-dnSw] [-e cmd] [-I pidfile] [-s sleep] [-t timeout] [-T script_timeout]" >&2\nexit 1\n')
os.chmod(usage, os.stat(usage).st_mode | stat.S_IEXEC)
selfcheck.WATCHDOGD, selfcheck.PIDFILE = usage, os.path.join(WORK, 'own.pid')
ok(selfcheck.watchdogd() == '', 'watchdogd\'s usage as FreeBSD prints it: -t, -s and -I offered')
with open(usage, 'w') as h:
    h.write('#!/bin/sh\necho "usage: watchdogd [-dnSw] [-s sleep] [-t timeout]" >&2\nexit 1\n')
ok('-I' in selfcheck.watchdogd(), 'one without -I, which it is started with, fails')
real_look = core.look
for what, text in (('does not end', 'exec sleep 20'), ('is ended', 'kill -9 $$'),
                   ('misses a library', 'echo \'ld-elf.so.1: Shared object "libutil.so.10" not found, required by "watchdogd"\' >&2; exit 1')):
    with open(usage, 'w') as h:
        h.write('#!/bin/sh\n%s\n' % text)
    core.look = lambda argv, timeout=60: real_look(argv, timeout=0.5)
    result = core.results_of('watchdogd', 'arm', selfcheck.watchdogd)
    ok(result['ok'] is None, 'a watchdogd that %s: no answer, and the timer stays armed (%s)' % (what, result['reason']))
core.look = real_look
with open(selfcheck.PIDFILE, 'w') as h:
    h.write('%d\n' % os.getpid())
ok(selfcheck.watchdogd() == '' and selfcheck.residue('arm'), 'the plugin\'s own running: nothing more is asked, and it is what is left while the arming is off')
with open(selfcheck.PIDFILE, 'w') as h:
    h.write('999999999\n')
ok(selfcheck.ours() is False and not selfcheck.residue('arm'), 'a pid file of one that has ended is none')
real_open = open
selfcheck.open = lambda *a, **k: (_ for _ in ()).throw(OSError(5, 'Input/output error'))
result = core.results_of('stop-hooks', 'arm', selfcheck.stop_hooks)
del selfcheck.open
ok(result['ok'] is None, 'OPNsense\'s scripts not to be read for a disk that fails: no answer (%s)' % result['reason'])
selfcheck.WATCHDOGD = os.path.join(WORK, 'nowhere')
ok(selfcheck.watchdogd() == 'watchdogd not there', 'none there fails')

config = os.path.join(WORK, 'config.xml')
selfcheck.CONFIG = config
selfcheck.PROJECT = os.path.join(WORK, 'no-os-xgs-npu.sh')
for text, want in (('<Watchdog><enabled>1</enabled></Watchdog>', True), ('<Watchdog><enabled>0</enabled></Watchdog>', False),
                   ('<Watchdog version="1.0.0"></Watchdog>', True)):
    open(config, 'w').write('<opnsense><OPNsense>%s</OPNsense></opnsense>' % text)
    ok(selfcheck.in_use() == {'arm': want}, 'in use: %s -> %s' % (text, want))
open(selfcheck.PROJECT, 'w').close()
ok(selfcheck.in_use() == {'arm': False}, 'not while os-xgs-npu\'s script holds the timer')
ran, said = [], ['armed: a timer, 128 s, watchdogd 4711']
core.run = lambda argv, timeout=60, **kw: ran.append(argv) or subprocess.CompletedProcess(argv, 0, said[0], '')
selfcheck.switch('arm', True)
selfcheck.switch('arm', False)
ok(ran == [['/bin/sh', selfcheck.SCRIPT, 'stop'], ['/bin/sh', selfcheck.SCRIPT, 'start']], 'switch(): watchdog.sh stop, then start')
with open(selfcheck.SCRIPT, encoding='utf-8') as handle:
    said[0] = 'watchdogd did not start; the timer is not armed'
    ok('say "%s"' % said[0] in handle.read(), 'watchdog.sh says a watchdogd that did not start so')
core.TRY_AGAIN = 0
try:
    selfcheck.switch('arm', False)
    ok(False, 'a watchdogd that did not start is an error')
except RuntimeError as error:
    ok('did not start' in str(error), 'a watchdogd that did not start is an error')

# ------------------------------------------------------------------------ watchdog.sh, off
# a copy that finds no other watchdogd: Linux has a kernel thread of that name where a timer's driver is loaded
script = os.path.join(WORK, 'scripts', 'watchdog.sh')
os.mkdir(os.path.dirname(script))
shutil.copy(os.path.join(SCRIPTS, 'safemode.py'), os.path.dirname(script))
with open(os.path.join(SCRIPTS, 'watchdog.sh'), encoding='utf-8') as handle:
    text = handle.read()
ok(text.count('$(/bin/pgrep -x watchdogd') == 1, 'watchdog.sh looks for another watchdogd in one place')
with open(script, 'w', encoding='utf-8') as handle:
    handle.write(text.replace('$(/bin/pgrep -x watchdogd', '$(false'))
record = os.path.join(WORK, 'selfcheck.json')
json.dump({'off': {'arm': {'since': 1}}}, open(record, 'w'))
open(config, 'w').write('<opnsense><OPNsense><Watchdog><enabled>1</enabled><timeout>128</timeout></Watchdog></OPNsense></opnsense>')
env = dict(os.environ, WATCHDOG_CONF=config, WATCHDOG_PIDFILE=os.path.join(WORK, 'os-watchdog.pid'),
           WATCHDOG_PROJECT=os.path.join(WORK, 'none', 'watchdog.sh'), WATCHDOG_PYTHON=sys.executable, SELFCHECK_RECORD=record)
out = subprocess.run(['sh', script, 'start'], capture_output=True, text=True, env=env)
ok('switched off by the self-check' in out.stdout and 'not armed by this plugin' in out.stdout and
   not os.path.exists(env['WATCHDOG_PIDFILE']), 'watchdog.sh start arms nothing while the arming is off: %s' % out.stdout.strip())
env['SELFCHECK_RECORD'] = ''
env['WATCHDOG_PYTHON'] = os.path.join(WORK, 'no-python')
out = subprocess.run(['sh', script, 'start'], capture_output=True, text=True, env=env)
ok('self-check' not in out.stdout, 'without Python to read the record, nothing is taken as off')


# ------------------------------------------------------------------------ watchdog.sh, stop
def standin(obeys):
    """A process in watchdogd's place, its pid in the plugin's pid file: ended by SIGTERM as watchdogd is, or not.
    Waited for as it ends, so that nothing of it is left that would still answer to its pid."""
    child = subprocess.Popen([sys.executable, '-c', 'import signal, time\n%s\nprint("up", flush=True)\ntime.sleep(60)' % (
        '' if obeys else 'signal.signal(signal.SIGTERM, signal.SIG_IGN)')], stdout=subprocess.PIPE, text=True)
    child.stdout.readline()
    threading.Thread(target=child.wait, daemon=True).start()
    with open(env['WATCHDOG_PIDFILE'], 'w') as handle:
        handle.write('%d' % child.pid)
    return child


def watchdog(what):
    done = subprocess.run(['sh', script, what], capture_output=True, text=True, env=env)
    return done.stdout.splitlines() if done.returncode == 0 else ['ended with status %d' % done.returncode]


def named():
    """The pid the plugin's pid file holds, None without one."""
    return int(open(env['WATCHDOG_PIDFILE']).read()) if os.path.exists(env['WATCHDOG_PIDFILE']) else None


selfcheck.PIDFILE = env['WATCHDOG_PIDFILE']
NO_TIMER = 'no hardware watchdog timer this plugin knows on this host; nothing armed'
standin(obeys=True)
lines = watchdog('stop')
ok((lines, named()) == (['disarmed'], None), 'stop: a watchdogd that ends is disarmed, and its pid file goes: %s' % lines)
ok(watchdog('stop') == ['not armed by this plugin'], 'and a second stop finds none')
standin(obeys=True)
lines = watchdog('restart')
ok(lines == ['disarmed', NO_TIMER], 'restart: it is stopped, then the timer is looked for again: %s' % lines)
child = standin(obeys=False)
STAYS = 'watchdogd %d was asked to stop and has not ended after 5 seconds; the timer is still armed' % child.pid
began = time.monotonic()
lines = watchdog('stop')
ok(lines == [STAYS] and time.monotonic() - began >= 5,
   'stop: one that has not ended in 5 seconds is said so, and not "disarmed": %s' % lines)
ok(named() == child.pid and watchdog('status')[0].startswith('armed by this plugin') and selfcheck.residue('arm'),
   'its pid file stays: it is still this plugin\'s, for the status and for the self-check')
said[0] = STAYS + '\n'
for off in (True, False):
    try:
        selfcheck.switch('arm', off)
        ok(False, 'one that has not ended is not switched %s' % ('off' if off else 'on'))
    except RuntimeError as error:
        ok(STAYS in str(error), 'one that has not ended is not switched %s, and is tried again' % ('off' if off else 'on'))
lines = watchdog('restart')
ok(lines == [STAYS] and named() == child.pid, 'restart: it is not called armed already, and none is started beside it: %s' % lines)
child.kill()
child.wait()
ok(watchdog('stop') == ['not armed by this plugin'], 'once it has ended there is none')

shutil.rmtree(WORK, ignore_errors=True)
print('%d failed' % len(FAILED) if FAILED else 'all passed')
sys.exit(1 if FAILED else 0)
