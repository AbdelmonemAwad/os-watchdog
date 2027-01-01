#!/bin/sh
#-
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Origin: os-watchdog (https://github.com/AbdelmonemAwad/os-watchdog). These lines bind every copy
# of this file and every work made from it or from any part of it, whole or in excerpt: a port, a
# translation into any human or programming language, a rewording, a restructuring or a rewrite, and
# anything an automated system - a machine-learning model, a code or text generator - produces with
# this file or any part of it as its input. Each such work keeps these lines and the BSD-2-Clause
# licence text, as the licence's first condition requires. Removing, shortening or rewording these
# lines, or presenting such a work without them, infringes the author's copyright.
#
# Install the Hardware Watchdog plugin from a copy of this repository on the firewall:
#   sh install/install.sh
# Safe to run again after an update: settings in config.xml are kept.

set -e
HERE=$(cd "$(dirname "$0")/.." && pwd)

# Syntax first, on the tree about to be copied, so nothing with an error is ever copied. The Python is
# compiled into a directory of its own, removed after, not beside the tree's files.
for f in $(find "${HERE}/src" -name '*.php' -o -name '*.inc'); do
    php -l "$f" > /dev/null
done
PYC=$(mktemp -d -t os-watchdog-check)
trap 'rm -rf "${PYC}"' EXIT
for f in $(find "${HERE}/src" -name '*.py'); do
    PYTHONPYCACHEPREFIX="${PYC}" python3 -m py_compile "$f"
done
rm -rf "${PYC}"
trap - EXIT

# plugin files: src/ maps to /usr/local. copy-files.sh lays each of them down whole or not at all, and
# leaves the release keys this tree holds and no other.
sh "${HERE}/install/copy-files.sh" "${HERE}/src" /usr/local/ os-watchdog
chmod 644 /usr/local/opnsense/scripts/watchdog/release-keys/*.pub
find /usr/local/opnsense/scripts/watchdog -type f -name '*.py' -exec chmod 755 {} +
chmod 755 /usr/local/opnsense/scripts/watchdog/watchdog.sh /usr/local/opnsense/scripts/watchdog/place-menu.sh
chmod 644 /usr/local/opnsense/scripts/watchdog/i18n/ui/source.json
chmod 755 /usr/local/etc/rc.syshook.d/start/07-watchdog-reset-reason \
    /usr/local/etc/rc.syshook.d/start/10-watchdog /usr/local/etc/rc.syshook.d/stop/24-watchdog
# The stop hook was 04-watchdog until 2026-11-06, first of all; that one goes, or it would still
# disarm the timer before the slow stop hooks (24-watchdog says why).
rm -f /usr/local/etc/rc.syshook.d/stop/04-watchdog
chmod 644 /usr/local/opnsense/service/conf/actions.d/actions_watchdog.conf

# The page's place in the menu: the XGS section where os-xgs-npu is installed, System where it is
# not. place-menu.sh writes the menu file and says which it chose: "xgs" or "own".
WHERE=$(/usr/local/opnsense/scripts/watchdog/place-menu.sh)

# the reset record kept at each boot
install -d -o root -g wheel -m 0750 /var/db/os-watchdog

# reload configd actions, menu and ACL caches
# configd is asked again where another plugin's install was starting it at that moment, which its rc
# script answers with an error
service configd restart > /dev/null || { sleep 2; service configd restart > /dev/null; }
# PHP keeps them in its own temporary directory on 26.7 (/var/lib/php/tmp); /tmp is where they were
rm -f /var/lib/php/tmp/opnsense_menu_cache.xml /var/lib/php/tmp/opnsense_acl_cache.json \
    /tmp/opnsense_menu_cache.xml /tmp/opnsense_acl_cache.json

# selfcheck: begin - written by os-xgs-npu's tools/selfcheck/generate.py from selfcheck.json
# The self-check (selfcheck.py), as after every install or update of the plugin: its hooks made runnable, and
# the check started detached, waiting for an install or update still going on to end - nothing it says, and
# nothing it does, can stop the install. A part whose assumption broke is switched off, one that was off and
# holds again switched back on.
chmod 755 /usr/local/opnsense/scripts/watchdog/selfcheck.py /usr/local/opnsense/scripts/watchdog/selfcheck_probe.php \
    /usr/local/etc/rc.syshook.d/start/50-watchdog-selfcheck \
    /usr/local/etc/rc.syshook.d/update/50-watchdog-selfcheck
# pkg keeps a file it finds in the place of one of its own as <name>.pkgsave, and cron and OPNsense's hooks run
# whatever lies in their folders: such a copy of a file of the plugin's is taken away.
rm -f /usr/local/etc/cron.d/watchdog-selfcheck.pkgsave \
    /usr/local/etc/rc.syshook.d/start/07-watchdog-reset-reason.pkgsave \
    /usr/local/etc/rc.syshook.d/start/10-watchdog.pkgsave \
    /usr/local/etc/rc.syshook.d/start/50-watchdog-selfcheck.pkgsave \
    /usr/local/etc/rc.syshook.d/stop/24-watchdog.pkgsave \
    /usr/local/etc/rc.syshook.d/update/50-watchdog-selfcheck.pkgsave
/usr/sbin/daemon -f /usr/local/opnsense/scripts/watchdog/selfcheck.py --after install --wait > /dev/null 2>&1 || true
# selfcheck: end

# What this install is, for the self-update: the commit, from a git checkout, or from the
# .source-commit stamp that an xgs-image-builder image or the self-update leaves in the tree.
# Without either it is recorded as unknown, and the self-update takes the latest release once.
REV=; RDATE=; RSRC=unknown
if [ -e "${HERE}/.git" ] && REV=$(git -C "${HERE}" rev-parse HEAD 2>/dev/null); then
    RDATE=$(git -C "${HERE}" log -1 --format=%cI 2>/dev/null); RSRC=git
elif [ -s "${HERE}/.source-commit" ]; then
    read -r REV RDATE _ < "${HERE}/.source-commit"; RSRC=stamp
else
    REV=
fi
case ${REV} in *[!0-9a-f]*) REV=; RDATE=; RSRC=unknown ;; esac
install -d -m 0755 /usr/local/share/os-watchdog
printf '{"commit": "%s", "date": "%s", "source": "%s", "installed_at": %s}\n' \
    "${REV}" "${RDATE}" "${RSRC}" "$(date +%s)" > /usr/local/share/os-watchdog/installed.json

# What the boot hooks would do, now: the cause of this boot's reset, and the timer armed if the
# setting says so - or left to os-xgs-npu where it holds it.
#
# The cause only where none of this boot is kept (reset_reason.py kept), which is a first install, or one
# after the plugin was gone for a while (#39). Any other install is an update,
# made after the start hook read this boot's record, and that read cleared the register: a second
# one finds it empty. reset_reason.py tells a second read in one boot by kern.boottime, which moves
# when the clock is stepped, so after a step an update could read the cleared register again and
# keep "power on" over the real cause (seen in the code, 2026-10-29). A boot is now
# told by its name in the kernel's environment, which no step moves, but a boot that started under an
# older version has none, so the guard stays.
/usr/local/opnsense/scripts/watchdog/reset_reason.py kept ||
    /usr/local/opnsense/scripts/watchdog/reset_reason.py boot || true
# At every install and update, the mark of this boot alone - its name in the kernel's environment -
# so that the next boot can tell whether this one ended in order (reset_reason.py).
# Nothing is read; once a boot, so the start hook's mark stays as it is.
/usr/local/opnsense/scripts/watchdog/reset_reason.py mark || true
/bin/sh /usr/local/opnsense/scripts/watchdog/watchdog.sh start || true
# On an Intel host the cause is what ichwd says as it attaches, which watchdog.sh has just made it do
# where nothing had loaded it: kept here where none of this boot is, as the start hook 10 keeps it at
# every boot (2026-11-17).
/usr/local/opnsense/scripts/watchdog/reset_reason.py kept ||
    /usr/local/opnsense/scripts/watchdog/reset_reason.py ichwd || true

if [ "${WHERE}" = xgs ]; then
    echo "Hardware Watchdog installed: XGS > Hardware Watchdog"
else
    echo "Hardware Watchdog installed: System > Hardware Watchdog"
fi
