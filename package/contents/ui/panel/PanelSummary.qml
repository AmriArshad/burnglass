// What the panel and its tooltip say, worked out from the backend. No drawing here.
import QtQuick
import "../shared"

QtObject {
    id: summary

    required property Backend backend
    // What the user wants to see in the panel (settings)
    property bool wantSession: true
    property bool wantWeek: true
    property bool wantTokens: true
    property bool wantHourglass: true

    readonly property var reply: backend.reply
    readonly property int now: backend.now
    readonly property var limits: reply ? reply.limits : null

    // --- Limits. Each one: {key, label, name, percent (null when not known), level}
    readonly property var session: limit("session", i18nc("5-hour limit, very short", "5h"), i18n("5-hour limit"))
    readonly property var week: limit("weekly_all", i18nc("weekly limit, very short", "week"), i18n("Weekly limit"))
    // A limit for one model or surface can stop the work while the other two look fine, so the
    // most used one joins them from the moment it is nearly used.
    readonly property var extra: {
        const others = limits ? limits.meters.filter(m => m.kind !== "session" && m.kind !== "weekly_all"
            && m.level !== "normal" && !Format.hasReset(m, now)) : [];
        const top = others.reduce((a, b) => a && a.percent >= b.percent ? a : b, null);
        return top ? describe(top, shorten(top.scope || top.label), top.label) : null;
    }
    // What the panel shows, null for the rest. A limit that the user hides still joins from the
    // moment it is nearly used, as the extra one does, so that it does not stop the work unseen.
    readonly property var cells: [
        wantSession || session.level !== "normal" ? session : null,
        wantWeek || week.level !== "normal" ? week : null,
        extra]
    readonly property bool showLimits: !message && cells.some(l => l)
    // At least one thing stays, also when the settings file says otherwise.
    readonly property bool hourglassOn: wantHourglass || !(wantSession || wantWeek || wantTokens)
    // Without a reading that is true now, nobody knows whether a hidden limit is nearly used. The
    // grey or empty hourglass then says so when nothing else in the panel does.
    readonly property bool showHourglass: hourglassOn || !message && reply !== null && !showLimits
        && (stale || limits.status === "failed" && limits.meters.length === 0)
    // The limit that matters most now, or null when none is known. Of those in the panel, so that
    // the hourglass fits the numbers beside it; of all when the panel shows none.
    readonly property var pressing: (cells.some(l => l) ? cells : [session, week])
        .reduce((a, b) => b && b.percent !== null && (!a || b.percent > a.percent) ? b : a, null)

    readonly property bool stale: limits !== null && limits.meters.length > 0 && Format.isStale(limits, now)
    // Beside the numbers and the sand that it is about
    readonly property bool showAge: stale && !message
    // "3h": the age of a stale reading in its biggest unit. Empty when it is not known.
    readonly property string oldAge: stale && limits.read_at <= now
        ? Format.duration(now - limits.read_at).split(" ")[0] : ""

    // --- Shown in place of the limits: {text, brief}, or null when there are limits to show
    readonly property var message: {
        if (!reply) {
            return backend.problems.length > 0
                ? { text: i18n("Not working"), brief: i18nc("very short", "Error"), alert: true } : null;
        }
        if (reply.setup === "claude_missing") {
            return { text: i18n("Claude Code not found"), brief: i18nc("very short", "Set up"), alert: true };
        }
        // Before the sign-in, as in the drop-down: an old version cannot say who is signed in.
        if (problemsOf("limits").some(p => p.code === "claude_old")) {
            return { text: i18n("Claude Code too old"), brief: i18nc("very short", "Too old"), alert: true };
        }
        switch (reply.setup) {
        case "signed_out":
            return { text: i18n("Not signed in"), brief: i18nc("very short", "Sign in"), alert: true };
        case "first_run":
            return "limits" in backend.failures || problemsOf("limits").length > 0
                ? { text: i18n("No reading"), brief: i18nc("very short", "Error"), alert: true }
                : { text: i18n("First reading…"), brief: "…", alert: false };
        }
        // Who shows only tokens needs no words about limits. A broken setup they must still see.
        return reply.limits.status === "no_plan" && (wantSession || wantWeek || hourglassOn)
            ? { text: i18n("No plan limits"), brief: i18nc("very short", "No plan"), alert: false } : null;
    }

    // --- Today's tokens
    // The count may be behind the logs: nothing answered for a while, or the logs, or some of
    // them, could not be read.
    readonly property bool tokensOld: reply !== null && (now - reply.generated_at > 600
        || "scan" in backend.failures
        || (backend.commandProblems.scan || []).some(p => p.source === "archive"
            || p.code === "internal" || p.code === "log_unreadable"))
    readonly property var tokens: {
        if (!reply || !reply.usage_today || dayOf(reply.generated_at) !== dayOf(now)) {
            return null;  // not known, or it is yesterday's
        }
        return reply.usage_today.tokens.total;
    }
    readonly property string tokensText: tokens === null ? "–" : Format.tokens(tokens)
    readonly property string tokensBrief: tokens === null ? "–" : brief(tokens)
    // Before Claude Code works, a zero says nothing.
    readonly property bool showTokens: wantTokens && (!message || reply !== null && (reply.setup === "ready" || tokens > 0))

    // --- In words. A Plasma tooltip shows eight lines at most.
    readonly property string title: reply && reply.sample ? i18n("Burnglass (sample data)") : i18n("Burnglass")
    readonly property string tooltip: {
        if (!reply) {
            return backend.problems.length > 0 ? backend.problems.map(p => p.message).join("\n") : i18n("Loading");
        }
        const meters = limits.meters.slice(0, 4).map(m => {
            if (Format.hasReset(m, now)) {
                return i18n("%1: has reset since the last reading", m.label);
            }
            const used = i18n("%1: %2 used", m.label, exactPercent(m.percent));
            return m.resets_at === null ? used
                : i18n("%1, resets in %2 (%3)", used, Format.duration(m.resets_at - now), clockTime(m.resets_at));
        });
        const age = limits.status === "no_plan" ? i18n("This sign-in has no plan limits")
            : limits.read_at === null ? i18n("Limits: not read yet")
            : stale ? i18n("Old reading: %1", Format.age(limits.read_at, now))
            : i18n("Limits: %1", Format.age(limits.read_at, now));
        const today = tokens === null ? i18n("Tokens today: not known")
            : tokensOld ? i18n("Tokens today: %1 or more (not up to date)", Format.exact(tokens))
            : i18n("Tokens today: %1, on this computer", Format.exact(tokens));
        const known = meters.concat(age, today);
        return known.concat(backend.problems.slice(0, 8 - known.length).map(p => p.message)).join("\n");
    }
    readonly property string spoken: {
        const parts = message ? [message.text] : cells.filter(l => l).map(l =>
            l.percent === null ? i18n("%1 not known", l.name) : i18n("%1 %2 used", l.name, Format.percent(l.percent)));
        if (showAge) {
            parts.push(i18n("Old reading"));
        }
        if (showTokens) {
            parts.push(tokens === null ? i18n("Tokens today not known") : i18n("%1 tokens today", tokensText));
        }
        return title + ". " + parts.join(". ");
    }

    function limit(kind: string, label: string, name: string): var {
        const meter = limits ? Format.meter(limits, kind) : null;
        return meter && !Format.hasReset(meter, now) ? describe(meter, label, meter.label)
            : { label: label, name: name, percent: null, level: "normal" };
    }

    function describe(meter: var, label: string, name: string): var {
        return { label: label, name: name, percent: meter.percent, level: meter.level };
    }

    // Names come from the server and can have any length.
    function shorten(name: string): string {
        return name.length > 12 ? name.slice(0, 11).trim() + "…" : name;
    }

    function problemsOf(source: string): var {
        return backend.problems.filter(p => p.source === source);
    }

    // At most four characters, for a narrow panel: 950, 9.9K, 31M, 1.2B
    function brief(count: real): string {
        const text = Format.tokens(count);
        const unit = text.slice(-1);
        const number = parseFloat(text);
        return count >= 999.5 && number >= 9.95 ? Math.round(number) + unit : text;
    }

    // 41.6 -> "41.6%". Never rounded up to a full 100%.
    function exactPercent(value: real): string {
        return Math.floor(value * 10 + (value > 99 ? 0 : 0.5)) / 10 + "%";
    }

    function dayOf(seconds: int): string {
        return new Date(seconds * 1000).toDateString();
    }

    // "14:13", or "Sun 17:00" when it is not today, in the user's own format
    function clockTime(seconds: int): string {
        const date = new Date(seconds * 1000);
        const time = date.toLocaleTimeString(Qt.locale(), Locale.ShortFormat);
        return dayOf(seconds) === dayOf(now) ? time : date.toLocaleDateString(Qt.locale(), "ddd") + " " + time;
    }
}
