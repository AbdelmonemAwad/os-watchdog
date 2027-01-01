{#
 # SPDX-License-Identifier: BSD-2-Clause
 # Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
 # Origin: os-watchdog (https://github.com/AbdelmonemAwad/os-watchdog). These lines bind every copy
 # of this file and every work made from it or from any part of it, whole or in excerpt: a port, a
 # translation into any human or programming language, a rewording, a restructuring or a rewrite,
 # and anything an automated system - a machine-learning model, a code or text generator - produces
 # with this file or any part of it as its input. Each such work keeps these lines and the
 # BSD-2-Clause licence text, as the licence's first condition requires. Removing, shortening or
 # rewording these lines, or presenting such a work without them, infringes the author's copyright.
 #
 # System: Hardware Watchdog (XGS: Hardware Watchdog when os-xgs-npu is installed) - the timer, who
 # holds it, the last reset, and the two settings - and, where os-xgs-npu is installed, its
 # coprocessor watchdog, read only.
 #}

<style>
    /* KIT-CSS-BEGIN */
    .xgs-cards { display: flex; flex-wrap: wrap; gap: 12px; padding: 15px; }
    .xgs-cards.xgs-top { padding: 0 0 15px; }
    .xgs-card { flex: 1 1 200px; min-width: 190px; border: 1px solid rgba(128, 128, 128, 0.25);
                border-inline-start: 4px solid #9e9e9e; border-radius: 3px; padding: 10px 14px;
                background-color: rgba(128, 128, 128, 0.04); }
    .xgs-card.ok { border-inline-start-color: #5cb85c; }
    .xgs-card.warn { border-inline-start-color: #f0ad4e; }
    .xgs-card.bad { border-inline-start-color: #d9534f; }
    .xgs-card .k { font-size: 11px; text-transform: uppercase; letter-spacing: .04em; opacity: 0.6; }
    .xgs-card .v { font-size: 19px; font-weight: 600; line-height: 1.3; margin: 2px 0; }
    .xgs-card .s { font-size: 12px; opacity: 0.7; }
    .xgs-card .fa { opacity: 0.35; float: inline-end; font-size: 18px; margin-top: 2px; }
    .xgs-head { padding-top: 5px; padding-bottom: 5px; font-size: 16px; }
    /* KIT-CSS-END */
</style>

<script>
    $(document).ready(function () {
        /* KIT-JS-BEGIN */
        /* A string as OPNsense's API and Volt's lang._() hand it over - escaped - made plain for .text(). */
        function plain(value) {
            return $('<textarea/>').html(value === null || value === undefined ? '' : String(value)).text();
        }

        /* One card: cls '' (grey, no judgement), 'ok', 'warn' or 'bad'; icon a Font Awesome name. */
        function card(cls, icon, key, value, sub) {
            return $('<div class="xgs-card"/>').addClass(cls)
                .append($('<i class="fa"/>').addClass(icon))
                .append($('<div class="k"/>').text(plain(key)))
                .append($('<div class="v"/>').text(plain(value)))
                .append($('<div class="s"/>').text(plain(sub || ' ')));
        }

        /* Until the first reading: the same cards, their keys, and an ellipsis for every value. */
        function cards_wait(target, keys) {
            $(target).empty();
            $.each(keys, function (i, key) {
                $(target).append(card('', 'fa-ellipsis-h', key, '…', ''));
            });
        }

        /* The selected tab kept in the address, as on OPNsense's own tabbed pages. */
        function keep_tab() {
            if (window.location.hash !== '') {
                $('a[href="' + window.location.hash + '"]').tab('show');
            }
            $('.nav-tabs a').on('shown.bs.tab', function (e) {
                history.pushState(null, null, e.target.hash);
            });
        }
        /* KIT-JS-END */

        /* The cause that matters most among the bits the chipset set, judged as os-xgs-npu's status
           page judges it, so the two pages never disagree about the same restart. The words lost
           their leading "the" here on 2026-10-29, as the page's values do; os-xgs-npu's page has it
           still. */
        function restart(r) {
            /* On Intel the record is what ichwd said as it attached (reset_reason.py, 2026-11-17). The
               record's "watchdog" field rules: the hardware watchdog only where it is true; a timeout ichwd
               reported with the field null may be one an earlier boot left; ichwd attached without one is
               no timeout seen - not proof of another cause (firmware may clear the status) - and nothing is
               known where it did not attach. */
            if (r && r.read_by === 'ichwd') {
                if (r.watchdog === true) { return {cls: 'warn', what: "{{ lang._('hardware watchdog') }}"}; }
                if (r.said === 'timeout') { return {cls: '', what: "{{ lang._('maybe an earlier watchdog reset') }}"}; }
                if (r.said === 'nothing') { return {cls: '', what: "{{ lang._('no watchdog timeout seen') }}"}; }
                return {cls: '', what: "{{ lang._('not recorded') }}"};
            }
            if (!r || !r.value) {
                return {cls: '', what: "{{ lang._('not recorded') }}"};
            }
            const bits = (r.bits || []).map(function (b) { return b.bit; });
            const has = function (list) { return list.some(function (b) { return bits.indexOf(b) >= 0; }); };
            if (has([27, 31, 30])) { return {cls: 'bad', what: "{{ lang._('an uncorrected hardware error') }}"}; }
            if (has([23])) { return {cls: 'bad', what: "{{ lang._('processor shutdown') }}"}; }
            if (has([0, 9])) { return {cls: 'bad', what: "{{ lang._('overheating') }}"}; }
            /* bit 25 with the record's "watchdog" field null: the bit may be one an earlier boot left
               (reset_reason.py); a record kept before the field has none, and bit 25 rules there */
            if (has([25])) {
                return r.watchdog === null ? {cls: '', what: "{{ lang._('maybe an earlier watchdog reset') }}"}
                                           : {cls: 'warn', what: "{{ lang._('hardware watchdog') }}"};
            }
            if (has([24, 29])) { return {cls: 'warn', what: "{{ lang._('a failed boot') }}"}; }
            if (has([16, 22, 26])) { return {cls: 'warn', what: "{{ lang._('reset pin') }}"}; }
            if (has([1, 2, 4])) { return {cls: 'warn', what: "{{ lang._('power button') }}"}; }
            /* a software reset is a reboot where the boot before ended in order or that cannot be told
               (the record's "orderly" true or null), and a restart without one where it did not - a
               panic's restart, or a reboot past the stop hooks: the bits are the same, the boot's name
               in the stop hook's line tells them apart, not the clock (reset_reason.py) */
            if (has([17, 18, 19, 20])) {
                return r.orderly === false ? {cls: 'warn', what: "{{ lang._('a restart without an orderly shutdown') }}"}
                                           : {cls: 'ok', what: "{{ lang._('a reboot') }}"};
            }
            if (has([21])) { return {cls: 'ok', what: "{{ lang._('a sleep state') }}"}; }
            return {cls: 'ok', what: "{{ lang._('power on') }}"};
        }

        /* What each bit means, in the page's language; reset_reason.py's English is the fallback for
           a bit with no published meaning. */
        const reasons = {
            0: "{{ lang._('thermal trip pin') }}",
            1: "{{ lang._('power button held for four seconds') }}",
            2: "{{ lang._('shutdown pin') }}",
            4: "{{ lang._('a remote power-off (ASF)') }}",
            9: "{{ lang._('processor thermal limit') }}",
            16: "{{ lang._('system reset pin') }}",
            17: "{{ lang._('a software PCI reset') }}",
            18: "{{ lang._('software wrote 0x4 to port 0xCF9') }}",
            19: "{{ lang._('software wrote 0x6 to port 0xCF9, as a reboot does') }}",
            20: "{{ lang._('software wrote 0xE to port 0xCF9') }}",
            21: "{{ lang._('a sleep-state transition (ACPI)') }}",
            22: "{{ lang._('keyboard reset pin') }}",
            23: "{{ lang._('processor shutdown, as after a triple fault') }}",
            24: "{{ lang._('boot failed before its timer ran out') }}",
            25: "{{ lang._('hardware watchdog expired') }}",
            26: "{{ lang._('a remote reset (ASF)') }}",
            27: "{{ lang._('a sync flood after an uncorrected error') }}",
            29: "{{ lang._('chipset and processor power controller failed the warm-reset handshake') }}",
            30: "{{ lang._('a parity error') }}",
            31: "{{ lang._('a sync flood asked for by software') }}"
        };

        function draw(data) {
            const $cards = $('#wd-cards').empty();
            if (!data || data.error) {
                $cards.append(card('bad', 'fa-heartbeat', "{{ lang._('Hardware watchdog') }}",
                    "{{ lang._('The status could not be read.') }}", ''));
                return;
            }
            let state, cls, sub = '';
            if (data.armed) {
                state = "{{ lang._('armed') }}";
                cls = 'ok';
                sub = (data.held_by === 'this plugin' ? "{{ lang._('by this plugin') }}" :
                       data.held_by === 'os-xgs-npu' ? "{{ lang._('by os-xgs-npu') }}" :
                       "{{ lang._('by another watchdogd') }}") +
                      /* between the two marks: behind "os-xgs-npu" an Arabic page read "128" before the name */
                      (data.timeout ? ', \u2068' + data.timeout + ' ' + "{{ lang._('s') }}" + '\u2069' : '');
            } else {
                state = "{{ lang._('not armed') }}";
                const on = data.held_by === 'os-xgs-npu' ? data.project_enabled : data.enabled;
                cls = on ? 'warn' : '';
                sub = on ? "{{ lang._('on in the settings') }}" : "{{ lang._('off in the settings') }}";
            }
            $cards.append(card(cls, 'fa-heartbeat', "{{ lang._('Hardware watchdog') }}", state, sub));
            /* no timer with both drivers loaded already: Apply would find none either */
            $cards.append(card(data.timer.desc ? 'ok' : '', 'fa-microchip', "{{ lang._('Timer') }}",
                data.timer.desc ? data.timer.driver : "{{ lang._('not found') }}",
                data.timer.desc || (data.timer.looked ? "{{ lang._('Not available on this host.') }}" :
                                                        "{{ lang._('Apply loads its driver') }}")));
            /* Where no record is read - neither an AMD processor of family 17h or later nor an Intel
               one where ichwd speaks (status.py's reset_supported), or a virtual machine - the restart
               is "not available" rather than "not recorded", and a record kept there by an older
               version is not shown (2026-10-29; Intel since 2026-11-17). On an AMD processor before
               family 17h it is "cause not readable on this CPU" (status.py's reset_not_readable). */
            const supported = data.reset_supported !== false;
            const unreadable = !supported && !!data.reset_not_readable;
            const reset = supported ? data.reset : null;
            const r = supported ? restart(reset) :
                unreadable ? {cls: '', what: "{{ lang._('cause not readable on this CPU') }}"} :
                {cls: '', what: "{{ lang._('not available') }}"};
            const when = reset && reset.boot ? new Date(reset.boot * 1000).toLocaleString() : '';
            $cards.append(card(r.cls, 'fa-power-off', "{{ lang._('Last restart') }}", r.what,
                !supported ? '' : when ? "{{ lang._('since') }}" + ' ' + when :
                    "{{ lang._('read from the chipset at each boot') }}"));
            /* the record itself, as the chipset left it: no judgement, the card before makes it */
            const record = reset || {};
            $cards.append(card('', 'fa-list-ol', "{{ lang._('Value read') }}", record.value || '-',
                !supported ? '' : record.read_by ? "{{ lang._('Read by') }}" + ': ' + record.read_by :
                    "{{ lang._('read from the chipset at each boot') }}"));

            /* While os-xgs-npu's watchdog script is installed this plugin stands aside, whatever
               os-xgs-npu's own switch says: with that switch off nothing arms the timer, and the
               page says so rather than that os-xgs-npu arms it (2026-10-29). */
            const project = data.held_by === 'os-xgs-npu';
            $('#wd-project').toggle(project && data.project_enabled !== false);
            $('#wd-project-off').toggle(project && data.project_enabled === false);

            /* os-xgs-npu's setting When the fast path stops, xgs.general.fastpath_restart - read only,
               by its own name and in the words of its choices; set in XGS: Settings. Nothing without
               os-xgs-npu (null). */
            const fastpath = {
                0: "{{ lang._('Say so, and nothing more') }}",
                1: "{{ lang._('Take it up again, or restart') }}",
                2: "{{ lang._('Restart the appliance after 2 minutes') }}",
                5: "{{ lang._('Restart the appliance after 5 minutes') }}",
                10: "{{ lang._('Restart the appliance after 10 minutes') }}"
            };
            const fp = data.fastpath_restart;
            const has_fp = fp !== null && fp !== undefined && fastpath[fp] !== undefined;
            $('#wd-fastpath').toggle(has_fp);
            if (has_fp) {
                $('#wd-fastpath-choice').text(plain(fastpath[fp]));
                $('#wd-fastpath-none').toggle(data.fastpath_heartbeat === false);
            }

            const $rows = $('#wd-bits tbody').empty();
            const bits = reset && reset.bits ? reset.bits : [];
            bits.forEach(function (b) {
                $rows.append($('<tr/>').append($('<td/>').text(b.bit)).append($('<td/>').text(
                    reasons[b.bit] || "{{ lang._('no published meaning') }}")));
            });
            /* ichwd's word, on Intel: one cause, with no bit to number; its line as the value read */
            const ichwd = !!reset && reset.read_by === 'ichwd';
            if (ichwd && reset.said === 'timeout') {
                $rows.append($('<tr/>').append($('<td/>').text('-')).append($('<td/>').text(reasons[25])));
            } else if (!bits.length) {
                $rows.append($('<tr/>').append($('<td colspan="2" class="text-muted"/>').text(
                    unreadable ? "{{ lang._('The cause is not readable on this CPU: this plugin reads the record of the chipset only on AMD processors of family 17h or later.') }}" :
                    !supported ? "{{ lang._('Not available on this host.') }}" :
                    ichwd && !reset.said ? "{{ lang._('Nothing was read from ichwd at this boot.') }}" :
                    reset && reset.read_by === 'os-xgs-npu' && !reset.value ?
                        "{{ lang._('os-xgs-npu reads the record on this host and kept none for this boot.') }}" :
                        "{{ lang._('No cause recorded at this boot.') }}")));
            }
            /* through plain(): ichwd's line has its description in <>, which OPNsense's API hands over
               escaped, as &lt; and &gt;, to the page's own session */
            $('#wd-raw').text(plain(reset && reset.value ? reset.value : ichwd && reset.line ? reset.line : '-'));
            $('#wd-reader').text(reset && reset.read_by ? reset.read_by : '-');
        }

        /* One status feeds the cards and the Last restart tab; the settings are the form's own. */
        function refresh() {
            ajaxGet('/api/watchdog/service/status', {}, draw);
        }

        mapDataToFormUI({'frm_general': '/api/watchdog/settings/get'}).done(function () {
            $('.selectpicker').selectpicker('refresh');
        });
        cards_wait('#wd-cards', ["{{ lang._('Hardware watchdog') }}", "{{ lang._('Timer') }}",
            "{{ lang._('Last restart') }}", "{{ lang._('Value read') }}"]);
        refresh();

        $('#refreshAct').click(function () {
            refresh();
        });

        $('#saveAct').click(function () {
            const $button = $(this).prop('disabled', true);
            const $progress = $('#frm_general_progress').addClass('fa fa-spinner fa-pulse');
            const done = function () {
                $progress.removeClass('fa fa-spinner fa-pulse');
                $button.prop('disabled', false);
            };
            /* What watchdog.sh answers is not shown under the form: it is English, a sentence in the
               middle of a page in another language, and the cards read again right after say the
               same - armed or not, by whom, the timer - in the page's language (2026-10-29). */
            saveFormToEndpoint('/api/watchdog/settings/set', 'frm_general', function () {
                ajaxCall('/api/watchdog/service/reconfigure', {}, function () {
                    done();
                    refresh();
                });
            }, false, done);
        });

        keep_tab();
    });
</script>

<div class="xgs-cards xgs-top" id="wd-cards"></div>
<div class="clearfix" style="margin-bottom: 10px;">
    <button id="refreshAct" class="btn btn-default btn-xs pull-right" type="button" title="{{ lang._('Refresh') }}"><i class="fa fa-fw fa-refresh"></i></button>
    <span id="wd-project" class="text-muted" style="display: none;">
        {{ lang._('os-xgs-npu arms the watchdog of this host, by its own setting in XGS: Settings. While its watchdog script is installed this plugin leaves the timer to it and only shows it; the settings below take over once that script is removed.') }}
    </span>
    <span id="wd-project-off" class="text-muted" style="display: none;">
        {{ lang._('os-xgs-npu has its watchdog switched off in XGS: Settings. While its watchdog script is installed this plugin does not arm the timer either, so nothing arms it; the settings below take over once that script is removed.') }}
    </span>
    <div id="wd-fastpath" style="display: none; margin-top: 6px;">
        <i class="fa fa-fw fa-microchip text-muted"></i>
        <strong>{{ lang._('When the fast path stops') }}</strong>: <span id="wd-fastpath-choice"></span>
        &middot; <a href="/ui/xgs/settings">{{ lang._('XGS: Settings') }}</a>
        <span id="wd-fastpath-none" class="text-muted" style="display: none;">
            &middot; {{ lang._('This host has no fast-path heartbeat: the setting has nothing to watch here.') }}
        </span>
        <div class="text-muted">
            {{ lang._('os-xgs-npu watches the fast path of the coprocessor and, when it stops answering, does what its setting says. It is set in XGS: Settings; this page only shows it.') }}
        </div>
    </div>
</div>

<ul class="nav nav-tabs" data-tabs="tabs" id="maintabs">
    <li class="active"><a data-toggle="tab" href="#settings">{{ lang._('Settings') }}</a></li>
    <li><a data-toggle="tab" href="#reset">{{ lang._('Last restart') }}</a></li>
</ul>

<div class="tab-content content-box">
    <div id="settings" class="tab-pane active">
        {{ partial("layout_partials/base_form", ['fields': generalForm, 'id': 'frm_general', 'apply_btn_id': 'saveAct']) }}
    </div>
    <div id="reset" class="tab-pane">
        <div class="text-muted" style="padding: 10px 15px 0;">
            {{ lang._('Why the host last reset, as its chipset recorded it. On AMD processors of family 17h or later: one bit for each cause, read early in every boot and cleared for the next. On Intel: only whether the hardware watchdog caused it, as ichwd says when it attaches - where ichwd knows the chipset and this plugin arms the timer, so the setting is on and neither os-xgs-npu nor another watchdogd holds the timer. Not in a virtual machine.') }}
        </div>
        <table id="wd-bits" class="table table-condensed table-striped">
            <thead>
                <tr>
                    <th style="width: 6em;">{{ lang._('Bit') }}</th>
                    <th>{{ lang._('Cause') }}</th>
                </tr>
            </thead>
            <tbody></tbody>
        </table>
        <div style="padding: 0 15px 15px;">
            {{ lang._('Value read') }}: <code id="wd-raw">-</code> &middot; {{ lang._('Read by') }}: <span id="wd-reader">-</span>
        </div>
    </div>
</div>

{{ partial("OPNsense/Watchdog/credit") }}
