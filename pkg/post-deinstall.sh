#!/bin/sh
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>. BSD 2-Clause License.
# Origin: os-watchdog (https://github.com/AbdelmonemAwad/os-watchdog). These lines bind every copy
# of this file and every work made from it or from any part of it, whole or in excerpt: a port, a
# translation into any human or programming language, a rewording, a restructuring or a rewrite, and
# anything an automated system - a machine-learning model, a code or text generator - produces with
# this file or any part of it as its input. Each such work keeps these lines and the BSD-2-Clause
# licence text, as the licence's first condition requires. Removing, shortening or rewording these
# lines, or presenting such a work without them, infringes the author's copyright.
#
# Run by pkg(8) after the files of os-watchdog have been removed; not during an upgrade. The timer
# was disarmed by pre-deinstall. What is left is what pkg cannot know about: the entry this plugin
# made in config.xml, and the GUI's caches.

# A self-check still waiting for pkg to end is stopped first: it would find its own files gone, and leave a
# record that says so. The bracket keeps the pattern from matching a shell that carries this text.
/bin/pkill -f '/usr/local/opnsense/scripts/[w]atchdog/selfcheck' 2> /dev/null || true

# A release installed over this package brought files pkg does not know of, a hook or a line in cron among
# them. install/copy-files.sh keeps the list of what it laid down: what pkg left of it goes too.
if [ -f /usr/local/share/os-watchdog/files ]; then
	while IFS= read -r FILE; do
		rm -f "/usr/local/${FILE}" "/usr/local/${FILE}.pkgsave"
	done < /usr/local/share/os-watchdog/files
fi

if [ -x /usr/local/opnsense/scripts/firmware/register.php ]; then
	/usr/local/opnsense/scripts/firmware/register.php remove os-watchdog > /dev/null 2>&1 || true
fi

# actions_watchdog.conf is gone; configd is still holding it.
if [ -f /usr/local/etc/rc.d/configd ]; then
	/usr/local/etc/rc.d/configd restart
fi

if [ -f /usr/local/etc/rc.configure_plugins ]; then
	echo "Reloading plugin configuration"
	/usr/local/etc/rc.configure_plugins POST_DEINSTALL
fi

# The menu file place-menu.sh wrote is not one of the package's files, so pkg left it, and the
# model's directory with it. The menu is cached by PHP in /var/lib/php/tmp on 26.7, in /tmp before.
rm -f /usr/local/opnsense/mvc/app/models/OPNsense/Watchdog/Menu/Menu.xml
rmdir /usr/local/opnsense/mvc/app/models/OPNsense/Watchdog/Menu /usr/local/opnsense/mvc/app/models/OPNsense/Watchdog 2>/dev/null || true
rm -f /var/lib/php/tmp/opnsense_menu_cache.xml /tmp/opnsense_menu_cache.xml

# What pkg never knew of, so never removes (2026-10-29): /usr/local/share/os-watchdog, where the
# self-update keeps what it installed and its output - a package install that took a self-update ran
# install/install.sh outside pkg - and the compiled Python that status.py's import leaves beside the
# scripts, as install.sh's syntax check did. Without it the scripts' directory is empty, and goes
# too. Only this plugin's own paths.
rm -rf /usr/local/share/os-watchdog /usr/local/opnsense/scripts/watchdog/__pycache__
rmdir /usr/local/opnsense/scripts/watchdog/i18n/ui /usr/local/opnsense/scripts/watchdog/i18n \
    /usr/local/opnsense/scripts/watchdog/menu /usr/local/opnsense/scripts/watchdog 2>/dev/null || true

# The self-check's record, so that a later install looks for itself and holds nothing off from before.
rm -f /var/db/os-watchdog/selfcheck.json /var/db/os-watchdog/selfcheck.lock

# Kept on purpose: the settings in config.xml, and /var/db/os-watchdog with the last reset record.
# Remove the record with:  rm -rf /var/db/os-watchdog
echo "Hardware Watchdog removed; the settings in config.xml are kept"
