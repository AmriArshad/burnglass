pragma ComponentBehavior: Bound
// The models of the chosen period: share, tokens and estimated cost. Names come from logs.
import QtQuick
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import "../shared"

GridLayout {
    id: section

    required property Backend backend
    required property string period  // "30d", "90d", "365d" or "all"
    required property string unit    // "tokens" or "cost": what the share and the order are about

    readonly property var totals: backend.history ? backend.history.periods[period] : null
    readonly property bool byCost: unit === "cost"
    // [{name, tokens, cost, share (percent, or null without a price)}], the largest first
    readonly property var models: {
        if (!totals) {
            return [];
        }
        const whole = byCost ? totals.cost.usd : totals.tokens.total;
        const list = totals.models.map(m => {
            const part = byCost ? m.cost.usd : m.tokens.total;
            return {
                name: m.name,
                tokens: m.tokens.total,
                cost: m.cost,
                share: part === null ? null : whole > 0 ? part / whole * 100 : 0
            };
        });
        return byCost ? list.sort((a, b) => (b.share ?? -1) - (a.share ?? -1)) : list;
    }

    // The bars go first when a large font needs the room.
    readonly property bool bars: width >= 20 * Mocha.textSize

    visible: models.length > 0
    columns: 5
    columnSpacing: Mocha.gap + Kirigami.Units.smallSpacing
    rowSpacing: Mocha.gap

    Accessible.role: Accessible.Grouping
    Accessible.name: i18n("Models")

    component Heading: Text {
        Layout.row: 0
        color: Mocha.subtext0
        font.pixelSize: Mocha.smallSize
        elide: Text.ElideRight
        Accessible.ignored: true
    }
    component Cell: Text {
        textFormat: Text.PlainText
        color: Mocha.text
        font.pixelSize: Mocha.textSize
        font.features: ({ tnum: 1 })
        maximumLineCount: 1
        horizontalAlignment: Text.AlignRight
        Accessible.ignored: true
    }

    function shareText(share: var): string {
        return share === null ? "–" : share > 0 && share < 1 ? "<1%" : Format.percent(share);
    }

    Heading {
        Layout.column: 0
        Layout.fillWidth: true
        text: i18n("Model")
    }
    Heading {
        Layout.column: 1
        Layout.columnSpan: 2
        text: !section.bars ? i18n("Share") : !section.byCost ? i18n("Share of tokens")
            : section.totals && section.totals.cost.partial ? i18n("Share of known cost") : i18n("Share of cost")
    }
    Heading {
        Layout.column: 3
        Layout.alignment: Qt.AlignRight
        text: i18n("Tokens")
    }
    Heading {
        Layout.column: 4
        Layout.alignment: Qt.AlignRight
        text: i18n("Est. cost")
    }

    Repeater {
        model: section.models
        Cell {
            required property var modelData
            required property int index
            objectName: "name"
            Layout.row: index + 1
            Layout.column: 0
            Layout.fillWidth: true
            Layout.minimumWidth: Kirigami.Units.gridUnit * 4
            Layout.preferredWidth: Kirigami.Units.gridUnit * 7
            horizontalAlignment: Text.AlignLeft
            text: modelData.name
            elide: Text.ElideRight
            Accessible.ignored: false
            Accessible.role: Accessible.StaticText
            Accessible.name: i18n("%1: %2 tokens, estimated cost %3, share %4", modelData.name,
                Format.exact(modelData.tokens), Format.cost(modelData.cost),
                modelData.share === null ? i18n("not known") : section.shareText(modelData.share))
        }
    }
    Repeater {
        model: section.models
        SegmentMeter {
            required property var modelData
            required property int index
            Layout.row: index + 1
            Layout.column: 1
            visible: section.bars
            Layout.fillWidth: true
            Layout.minimumWidth: Kirigami.Units.gridUnit * 3
            Layout.preferredWidth: Kirigami.Units.gridUnit * 5
            Layout.maximumWidth: Kirigami.Units.gridUnit * 6
            known: modelData.share !== null
            percent: modelData.share ?? 0
            fillColor: Mocha.accent
            trackColor: known ? Mocha.surface0 : Mocha.unknown
        }
    }
    Repeater {
        model: section.models
        Cell {
            required property var modelData
            required property int index
            objectName: "share"
            Layout.row: index + 1
            Layout.column: 2
            Layout.alignment: Qt.AlignRight
            text: section.shareText(modelData.share)
        }
    }
    Repeater {
        model: section.models
        Cell {
            required property var modelData
            required property int index
            objectName: "tokens"
            Layout.row: index + 1
            Layout.column: 3
            Layout.alignment: Qt.AlignRight
            text: Format.tokens(modelData.tokens)
        }
    }
    Repeater {
        model: section.models
        Cell {
            required property var modelData
            required property int index
            objectName: "cost"
            Layout.row: index + 1
            Layout.column: 4
            Layout.alignment: Qt.AlignRight
            text: Format.cost(modelData.cost)
            color: modelData.cost.usd === null ? Mocha.subtext0 : Mocha.text
        }
    }
}
