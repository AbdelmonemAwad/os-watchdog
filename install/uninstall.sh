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
# Remove the Hardware Watchdog plugin files. Settings stay in config.xml and the last reset record in
# /var/db/os-watchdog, so a later reinstall picks up where it left off.

# Disarmed first, while the script that knows how is still here: a timer left armed with nothing to
# disarm it would stay so until the next restart, and its watchdogd with it.
if [ -f /usr/local/opnsense/scripts/watchdog/watchdog.sh ]; then
    /bin/sh /usr/local/opnsense/scripts/watchdog/watchdog.sh stop || true
fi

# selfcheck: begin - written by os-xgs-npu's tools/selfcheck/generate.py from selfcheck.json
# The self-check (selfcheck.py): a run still going stopped, and its hooks, its hourly look and its line in
# OPNsense's status removed by their own names. The bracket keeps the pattern from matching a shell that
# carries this text.
/bin/pkill -f '/usr/local/opnsense/scripts/[w]atchdog/selfcheck' 2> /dev/null || true
rm -f /usr/local/etc/rc.syshook.d/start/50-watchdog-selfcheck \
    /usr/local/etc/rc.syshook.d/update/50-watchdog-selfcheck \
    /usr/local/etc/cron.d/watchdog-selfcheck \
    /usr/local/opnsense/mvc/app/library/OPNsense/System/Status/WatchdogSelfCheckStatus.php
# pkg keeps a file it finds in the place of one of its own as <name>.pkgsave, and cron and OPNsense's hooks run
# whatever lies in their folders: such a copy of a file of the plugin's is taken away.
rm -f /usr/local/etc/cron.d/watchdog-selfcheck.pkgsave \
    /usr/local/etc/rc.syshook.d/start/07-watchdog-reset-reason.pkgsave \
    /usr/local/etc/rc.syshook.d/start/10-watchdog.pkgsave \
    /usr/local/etc/rc.syshook.d/start/50-watchdog-selfcheck.pkgsave \
    /usr/local/etc/rc.syshook.d/stop/24-watchdog.pkgsave \
    /usr/local/etc/rc.syshook.d/update/50-watchdog-selfcheck.pkgsave
# selfcheck: end
# its record too, so that a later install looks for itself and holds nothing off from before
rm -f /var/db/os-watchdog/selfcheck.json /var/db/os-watchdog/selfcheck.lock

rm -rf /usr/local/share/os-watchdog
rm -f /usr/local/etc/rc.syshook.d/start/07-watchdog-reset-reason
rm -f /usr/local/etc/rc.syshook.d/start/10-watchdog
# the stop hook by both names: 24-watchdog, and 04-watchdog on an install from before 2026-11-06
rm -f /usr/local/etc/rc.syshook.d/stop/24-watchdog /usr/local/etc/rc.syshook.d/stop/04-watchdog
rm -f /usr/local/opnsense/service/conf/actions.d/actions_watchdog.conf
rm -rf /usr/local/opnsense/scripts/watchdog
# the menu file place-menu.sh wrote, which is not one of src/'s files
rm -f /usr/local/opnsense/mvc/app/models/OPNsense/Watchdog/Menu/Menu.xml
rmdir /usr/local/opnsense/mvc/app/models/OPNsense/Watchdog/Menu 2>/dev/null || true
rm -rf /usr/local/opnsense/mvc/app/models/OPNsense/Watchdog
rm -rf /usr/local/opnsense/mvc/app/controllers/OPNsense/Watchdog
rm -rf /usr/local/opnsense/mvc/app/views/OPNsense/Watchdog
service configd restart > /dev/null
# PHP keeps them in its own temporary directory on 26.7 (/var/lib/php/tmp); /tmp is where they were
rm -f /var/lib/php/tmp/opnsense_menu_cache.xml /var/lib/php/tmp/opnsense_acl_cache.json \
    /tmp/opnsense_menu_cache.xml /tmp/opnsense_acl_cache.json
echo "Hardware Watchdog removed"
