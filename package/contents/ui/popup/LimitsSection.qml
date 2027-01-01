pragma ComponentBehavior: Bound
// The limits in the drop-down: the hourglass and the big number for the most pressing one, then
// a row for each of the others. Without any reading it says why.
import QtQuick
import QtQuick.Layouts
import "../shared"

Item {
    id: section

    required property Backend backend

    readonly property var reply: backend.reply
    readonly property int now: backend.now
    readonly property var limits: reply ? reply.limits : null
    readonly property var meters: limits ? limits.meters : []
    readonly property bool old: limits !== null && Format.isStale(limits, now)

    // The highest percent that is still true. When every window has reset, the first meter, and
    // the big number is a dash.
    readonly property var pressing: {
        const known = meters.filter(m => !Format.hasReset(m, now));
        return known.reduce((a, b) => a && a.percent >= b.percent ? a : b, null) || meters[0] || null;
    }
    readonly property bool known: pressing !== null && !Format.hasReset(pressing, now)
    // The hero first, the others in the server's order
    readonly property var order: pressing ? [pressing].concat(meters.filter(m => m !== pressing)) : []

    // Shown when there is no meter: {title, text}
    readonly property var message: {
        if (meters.length > 0) {
            return null;
        }
        if (!reply) {
            return backend.problems.length > 0 ? { title: i18n("Not working"), text: i18n("Nothing could be read.") }
                : { title: i18n("Loading…"), text: "" };
        }
        if (limits.status === "no_plan") {
            return {
                title: i18n("No plan limits"),
                text: i18n("Claude Code is signed in without a plan that has limits, for example with an API key.")
            };
        }
        if (limits.status === "ok") {
            return { title: i18n("No limits"), text: i18n("Claude Code answered, but it named no limits.") };
        }
        if (backend.running.includes("limits")) {
            return { title: i18n("Reading the limits…"), text: i18n("This takes a few seconds.") };
        }
        return limits.status === "failed" ? { title: i18n("No reading"), text: i18n("The limits could not be read.") }
            : { title: i18n("Not read yet"), text: i18n("The limits follow with the first reading.") };
    }

    // The hourglass takes at most a quarter of the width, and is never higher than the rows.
    readonly property int widest: Math.floor(width * 0.24 / 7) * 7
    readonly property int space: 2 * Mocha.gap
    // Side by side or not is decided for all rows together, and without the height, which depends on it.
    readonly property bool stacked: {
        let needed = 0;
        for (let i = 0; i < rows.count; i++) {
            const row = rows.itemAt(i) as LimitRow;
            needed = Math.max(needed, row ? row.roomNeeded : 0);
        }
        return width > 0 && needed > width - widest - space;
    }

    implicitHeight: Math.max(glass.height, message ? words.implicitHeight : list.implicitHeight)

    Accessible.role: Accessible.Grouping
    Accessible.name: i18n("Limits")

    Hourglass {
        id: glass
        block: section.message ? Math.round(Mocha.textSize * 0.6)
            : Math.max(4, Math.min(section.widest / 7, Math.floor(list.implicitHeight / 10)))
        known: section.known
        percent: section.known ? section.pressing.percent : 0
        frameColor: section.known ? section.old ? Mocha.overlay1 : Mocha.subtext0 : Mocha.unknown
        usedColor: section.old || !section.known ? Mocha.oldFill : Mocha.level[section.pressing.level]
        leftColor: Mocha.surface2
    }

    ColumnLayout {
        id: list
        visible: section.message === null
        x: glass.width + section.space
        width: section.width - x
        spacing: section.space

        Repeater {
            id: rows
            model: section.order

            LimitRow {
                required property var modelData
                required property int index
                Layout.fillWidth: true
                meter: modelData
                now: section.now
                old: section.old
                hero: index === 0
                stacked: section.stacked
            }
        }
    }

    ColumnLayout {
        id: words
        visible: section.message !== null
        x: list.x
        width: list.width
        y: Math.round((section.height - height) / 2)
        spacing: 0

        Text {
            Layout.fillWidth: true
            text: section.message ? section.message.title : ""
            color: Mocha.text
            font.pixelSize: Mocha.titleSize
            font.bold: true
            wrapMode: Text.WordWrap
        }
        Text {
            Layout.fillWidth: true
            visible: text !== ""
            text: section.message ? section.message.text : ""
            color: Mocha.subtext0
            font.pixelSize: Mocha.textSize
            wrapMode: Text.WordWrap
        }
    }
}
