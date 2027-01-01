// History in the drop-down: the period and the unit, the total, and the graph.
import QtQuick
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import "../shared"
import "History.js" as History

ColumnLayout {
    id: section

    required property Backend backend
    // The totals and the models below follow the period.
    property string period: "30d"  // 30d, 90d, 365d, all
    property string unit: "tokens"  // tokens, cost

    readonly property var history: backend.history
    readonly property bool ready: history !== null && history.days.length > 0
    readonly property var range: ready ? history.periods[period] : null
    readonly property var grouped: ready ? History.group(history, period, Math.floor(graph.width)) : { step: "day", columns: [] }
    readonly property var columns: grouped.columns
    readonly property var marked: graph.marked >= 0 ? columns[graph.marked] : null
    // A day and a month name one day only within a year.
    readonly property bool withYear: ready && columns.length > 0
        && History.serial(range.to) - History.serial(columns[0].from) > 300

    readonly property bool loading: !backend.historyLoaded && !("history" in backend.failures)
    // There is a history, and it is on its way. Keep its place, so that the drop-down does not jump.
    readonly property bool coming: loading && backend.reply !== null && backend.reply.usage_today !== null
    readonly property string message: ready ? ""
        : coming ? i18n("Loading the history…")
        : backend.running.includes("scan") ? i18n("Reading Claude Code's logs…")
        : loading ? i18n("Loading the history…")
        : history === null ? i18n("The history is not known.")
        : i18n("No use of Claude Code found on this computer yet.")

    readonly property string heading: !ready ? "" : marked === null
        ? amount(Format.tokens(range.tokens.total), range.tokens.total, range.cost)
        : History.columnText(marked, grouped.step, withYear) + " · " + (marked.known
            ? amount(Format.exact(marked.tokens), marked.tokens, marked.cost) : i18n("no history"))

    function amount(text: string, tokens: real, cost: var): string {
        if (unit === "cost") {
            return cost.usd === null ? i18n("no price") : i18n("%1 estimated", Format.cost(cost));
        }
        return tokens === 1 ? i18n("1 token") : i18n("%1 tokens", text);
    }

    spacing: Mocha.gap

    onPeriodChanged: graph.markedDay = ""

    component Quiet: Text {
        textFormat: Text.PlainText
        color: Mocha.subtext0
        font.pixelSize: Mocha.smallSize
    }

    Quiet {
        objectName: "message"
        Layout.fillWidth: true
        visible: !section.ready
        Layout.preferredHeight: section.coming ? periods.implicitHeight + big.height + graph.implicitHeight
            + from.implicitHeight + 2 * Mocha.gap + Kirigami.Units.smallSpacing : implicitHeight
        text: section.message
        font.pixelSize: Mocha.textSize
        wrapMode: Text.WordWrap
    }

    // Side by side, or below each other when the words are long.
    GridLayout {
        Layout.fillWidth: true
        visible: section.ready
        columns: periods.implicitWidth + units.implicitWidth + 2 * Mocha.gap <= section.width ? 2 : 1
        rowSpacing: 0

        ChoiceRow {
            id: periods
            Layout.fillWidth: true
            name: i18n("Period")
            choices: [
                { value: "30d", text: i18n("1 month") },
                { value: "90d", text: i18n("90 days") },
                { value: "365d", text: i18n("1 year") },
                { value: "all", text: i18n("All time") }
            ]
            current: section.period
            onChosen: value => section.period = value
        }
        ChoiceRow {
            id: units
            Layout.alignment: parent.columns === 2 ? Qt.AlignRight : Qt.AlignLeft
            name: i18n("Unit")
            choices: [{ value: "tokens", text: i18n("Tokens") }, { value: "cost", text: i18n("Cost") }]
            current: section.unit
            onChosen: value => section.unit = value
        }
    }

    Item {
        Layout.fillWidth: true
        visible: section.ready
        implicitHeight: big.height

        // Keeps the height and the baseline while the heading changes its size.
        FontMetrics {
            id: big
            font.pixelSize: Mocha.textSize * 2
            font.bold: true
        }
        Text {
            id: total
            objectName: "heading"
            y: big.ascent - baselineOffset
            width: Math.min(implicitWidth, parent.width)
            text: section.heading
            textFormat: Text.PlainText
            color: Mocha.text
            font.pixelSize: section.marked ? Mocha.titleSize : Mocha.textSize * 2
            font.bold: true
            font.features: ({ tnum: 1 })
            fontSizeMode: Text.HorizontalFit
            minimumPixelSize: Mocha.smallSize
        }
        Quiet {
            objectName: "starts"
            visible: section.ready && section.marked === null && section.history.first_day > section.range.from
            anchors.left: total.right
            anchors.leftMargin: Mocha.gap
            anchors.right: parent.right
            y: big.ascent - baselineOffset
            text: visible ? i18n("history starts %1", History.dateText(section.history.first_day,
                section.withYear ? "d MMM yyyy" : "d MMM")) : ""
            elide: Text.ElideRight
        }
    }

    ColumnLayout {
        Layout.fillWidth: true
        visible: section.ready
        spacing: Kirigami.Units.smallSpacing

        HistoryGraph {
            id: graph
            Layout.fillWidth: true
            columns: section.columns
            unit: section.unit

            Accessible.role: Accessible.Chart
            Accessible.name: section.heading

            Quiet {
                objectName: "nothing"
                anchors.centerIn: parent
                visible: section.ready && graph.most === 0 && graph.dotted.length === 0
                text: i18n("No use in this period")
            }
        }
        RowLayout {
            Layout.fillWidth: true

            Quiet {
                id: from
                objectName: "from"
                text: section.columns.length ? History.dateText(section.columns[0].from, section.withYear ? "d MMM yyyy" : "d MMM") : ""
            }
            Quiet {
                objectName: "step"
                Layout.fillWidth: true
                horizontalAlignment: Text.AlignHCenter
                text: section.grouped.step === "week" ? i18n("each step is 7 days")
                    : section.grouped.step === "month" ? i18n("each step is a month") : ""
                elide: Text.ElideRight
            }
            Quiet {
                objectName: "to"
                text: section.range ? History.dateText(section.range.to, section.withYear ? "d MMM yyyy" : "d MMM") : ""
            }
        }
        RowLayout {
            objectName: "dotKey"
            visible: graph.dotted.length > 0
            spacing: Kirigami.Units.smallSpacing

            Rectangle {
                implicitWidth: 4
                implicitHeight: 4
                color: Mocha.subtext0
            }
            Quiet {
                text: i18n("some tokens have no price and are left out")
            }
        }
    }
}
