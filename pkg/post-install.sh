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
# Run by pkg(8) after the files of os-watchdog are in place, on install and on upgrade alike.
# tools/make-package.sh inlines it into the package manifest. The first block and the
# registration are what every OPNsense plugin runs; what install/install.sh does besides - the
# chmod lines, the syntax checks - is not repeated here, for the reasons os-netreport's
# post-install gives.

# configd reads actions_watchdog.conf once, at start.
if [ -f /usr/local/etc/rc.d/configd ]; then
	/usr/local/etc/rc.d/configd restart
fi

# The stop hook was 04-watchdog until 2026-11-06, first of all; stop/24-watchdog says why it is not
# any more. install/install.sh takes the old one away, and so does this: a host that had it from the
# installer - by hand, by the self-update, from an image - and then takes this package keeps it,
# because pkg(8) never knew the file, and it would still disarm the timer before the slow stop hooks.
rm -f /usr/local/etc/rc.syshook.d/stop/04-watchdog

# The reset record kept at each boot, made here first so it is never world-readable.
install -d -o root -g wheel -m 0750 /var/db/os-watchdog

if [ -f /usr/local/opnsense/mvc/script/run_migrations.php ]; then
	/usr/local/opnsense/mvc/script/run_migrations.php OPNsense/Watchdog
fi

# In config.xml's system/firmware/plugins, so System > Firmware > Plugins lists it as managed.
if [ -x /usr/local/opnsense/scripts/firmware/register.php ]; then
	/usr/local/opnsense/scripts/firmware/register.php install os-watchdog > /dev/null 2>&1 || true
fi

if [ -f /usr/local/etc/rc.configure_plugins ]; then
	echo "Reloading plugin configuration"
	/usr/local/etc/rc.configure_plugins POST_INSTALL
fi

# What the boot hooks would do, now: the cause of this boot's reset, and the timer armed if the
# setting says so - left alone where os-xgs-npu holds it, and left running across an upgrade.
#
# The cause only where none of this boot is kept (reset_reason.py kept): an upgrade comes after the start
# hook read this boot's record and cleared the register, and a second read after a clock step can
# keep the empty register over the real cause - install/install.sh says why.
/usr/local/opnsense/scripts/watchdog/reset_reason.py kept > /dev/null 2>&1 ||
    /usr/local/opnsense/scripts/watchdog/reset_reason.py boot > /dev/null 2>&1 || true
# At every install and upgrade, the mark of this boot alone - install/install.sh says why.
/usr/local/opnsense/scripts/watchdog/reset_reason.py mark > /dev/null 2>&1 || true
/bin/sh /usr/local/opnsense/scripts/watchdog/watchdog.sh start || true
# On an Intel host, what ichwd said as watchdog.sh loaded it - install/install.sh says why.
/usr/local/opnsense/scripts/watchdog/reset_reason.py kept > /dev/null 2>&1 ||
    /usr/local/opnsense/scripts/watchdog/reset_reason.py ichwd > /dev/null 2>&1 || true

# The page's place in the menu: the XGS section where os-xgs-npu is installed, System where it is
# not. The menu file is not one of the package's files; place-menu.sh writes it and says which it
# chose.
WHERE=
if [ -x /usr/local/opnsense/scripts/watchdog/place-menu.sh ]; then
	WHERE=$(/usr/local/opnsense/scripts/watchdog/place-menu.sh) || WHERE=
fi
case "${WHERE}" in
xgs)	echo "Hardware Watchdog installed: the page is at XGS > Hardware Watchdog" ;;
own)	echo "Hardware Watchdog installed: the page is at System > Hardware Watchdog" ;;
*)	echo "Hardware Watchdog installed; its menu file was not written: run /usr/local/opnsense/scripts/watchdog/place-menu.sh" ;;
esac

# selfcheck: begin - written by os-xgs-npu's tools/selfcheck/generate.py from selfcheck.json
# pkg keeps a file it finds in the place of one of its own as <name>.pkgsave, and cron and OPNsense's hooks run
# whatever lies in their folders: such a copy of a file of the plugin's is taken away.
rm -f /usr/local/etc/cron.d/watchdog-selfcheck.pkgsave \
    /usr/local/etc/rc.syshook.d/start/07-watchdog-reset-reason.pkgsave \
    /usr/local/etc/rc.syshook.d/start/10-watchdog.pkgsave \
    /usr/local/etc/rc.syshook.d/start/50-watchdog-selfcheck.pkgsave \
    /usr/local/etc/rc.syshook.d/stop/24-watchdog.pkgsave \
    /usr/local/etc/rc.syshook.d/update/50-watchdog-selfcheck.pkgsave
# The self-check (selfcheck.py), as after every install or update of the plugin. pkg is still in its
# transaction here, so it is started detached and waits (--wait) until pkg and OPNsense's firmware run have
# ended. install/install.sh runs the same.
if [ -x /usr/local/opnsense/scripts/watchdog/selfcheck.py ]; then
	/usr/sbin/daemon -f /usr/local/opnsense/scripts/watchdog/selfcheck.py --after install --wait > /dev/null 2>&1 || true
fi
# selfcheck: end
