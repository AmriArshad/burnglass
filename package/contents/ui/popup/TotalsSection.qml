pragma ComponentBehavior: Bound
// The chosen period in numbers: tokens by type with one stacked bar, replies, cost and what the
// cache saved. Hidden without any history, because the history section then says why.
import QtQuick
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import "../shared"

ColumnLayout {
    id: section

    required property Backend backend
    required property string period  // "30d", "90d", "365d" or "all"
    required property string unit    // "tokens" or "cost": what the history's heading adds up

    readonly property var totals: backend.history && backend.history.first_day ? backend.history.periods[period] : null
    readonly property bool empty: totals !== null && totals.tokens.total === 0

    // One column for each, with the parts that it adds up
    readonly property var types: [
        { label: i18n("Input"), parts: ["input"] },
        { label: i18n("Cache read"), parts: ["cache_read"] },
        { label: i18n("Cache write"), parts: ["cache_write_5m", "cache_write_1h"] },
        { label: i18n("Output"), parts: ["output"] }
    ]

    visible: totals !== null
    spacing: Mocha.gap

    Accessible.role: Accessible.Grouping
    Accessible.name: i18n("Totals")

    // As many columns as fit. With a large font the last ones move to a second line.
    component Totals: GridLayout {
        id: grid
        property int most: 5
        readonly property var cells: visibleChildren.filter(item => item instanceof Total)
        readonly property real together: cells.reduce((sum, item) => sum + item.implicitWidth + columnSpacing, -columnSpacing)
        readonly property real widest: Math.max(1, ...cells.map(item => item.implicitWidth))

        visible: !section.empty
        Layout.fillWidth: true
        columns: together <= width ? most : Math.max(1, Math.min(3, Math.floor((width + columnSpacing) / (widest + columnSpacing))))
        columnSpacing: Kirigami.Units.smallSpacing
        rowSpacing: Mocha.gap
    }
    component Total: ColumnLayout {
        id: total
        property string label
        property string number
        property string spokenNumber: number
        property var swatches: []

        spacing: Kirigami.Units.smallSpacing
        Accessible.role: Accessible.StaticText
        Accessible.name: i18n("%1: %2", label, spokenNumber)

        RowLayout {
            spacing: Kirigami.Units.smallSpacing
            Repeater {
                model: total.swatches
                Rectangle {
                    required property string modelData
                    objectName: "swatch"
                    implicitWidth: 8
                    implicitHeight: 8
                    color: Mocha.tokenType[modelData]
                }
            }
            Text {
                Layout.fillWidth: true
                text: total.label
                color: Mocha.subtext0
                font.pixelSize: Mocha.smallSize
                elide: Text.ElideRight
                Accessible.ignored: true
            }
        }
        Figure {
            text: total.number
            size: Mocha.titleSize
            weight: Font.Bold
            color: Mocha.text
        }
    }
    Text {
        visible: section.empty
        Layout.fillWidth: true
        text: i18n("No replies in this period.")
        color: Mocha.subtext0
        font.pixelSize: Mocha.textSize
        wrapMode: Text.WordWrap
    }

    Totals {
        id: typeTotals
        Repeater {
            id: columns
            model: section.types
            Total {
                required property var modelData
                readonly property real count: section.totals
                    ? modelData.parts.reduce((sum, part) => sum + section.totals.tokens[part], 0) : 0
                label: modelData.label
                number: Format.tokens(count)
                spokenNumber: i18n("%1 tokens", Format.exact(count))
                swatches: modelData.parts
            }
        }
        Total {
            Layout.fillWidth: false
            label: i18n("Replies")
            number: section.totals ? Format.exact(section.totals.replies) : ""
        }
    }

    // The stacked bar. Every type that was used keeps at least a few pixels.
    Row {
        id: bar
        objectName: "stack"
        visible: !section.empty
        Layout.fillWidth: true
        spacing: 2
        Accessible.ignored: true

        readonly property int smallest: 3
        readonly property var used: section.totals ? ["input", "cache_read", "cache_write_5m", "cache_write_1h", "output"]
            .filter(type => section.totals.tokens[type] > 0) : []
        // Whole pixels that add up to the width. What the small ones get too much, the largest gives.
        readonly property var widths: {
            const room = width - spacing * (used.length - 1);
            const sizes = used.map(type => Math.max(smallest,
                Math.floor(room * section.totals.tokens[type] / section.totals.tokens.total)));
            const largest = sizes.indexOf(Math.max(...sizes));
            sizes[largest] += room - sizes.reduce((a, b) => a + b, 0);
            return sizes;
        }

        Repeater {
            model: bar.used
            Rectangle {
                required property string modelData
                required property int index
                objectName: modelData
                width: Math.max(0, bar.widths[index] || 0)
                height: 8
                color: Mocha.tokenType[modelData]
            }
        }
    }

    Totals {
        id: figures
        // The second number stands below the third type, when there is room.
        readonly property Item third: columns.count > 2 ? columns.itemAt(2) : null
        readonly property real half: third && typeTotals.columns === 5 ? third.x - columnSpacing : 0
        most: 2
        columnSpacing: 2 * Mocha.gap
        Layout.topMargin: Kirigami.Units.smallSpacing

        // The heading of the history has the one, so this has the other.
        Total {
            visible: section.unit !== "cost"
            Layout.fillWidth: false
            Layout.minimumWidth: figures.half
            label: section.totals && section.totals.cost.partial && section.totals.cost.usd !== null
                ? i18n("Estimated cost, partial") : i18n("Estimated cost")
            number: section.totals ? Format.cost(section.totals.cost) : ""
        }
        Total {
            visible: section.unit === "cost"
            Layout.fillWidth: false
            Layout.minimumWidth: figures.half
            label: i18n("All tokens")
            number: section.totals ? Format.tokens(section.totals.tokens.total) : ""
            spokenNumber: section.totals ? Format.exact(section.totals.tokens.total) : ""
        }
        Total {
            visible: section.totals !== null && section.totals.cost.cache_savings_usd !== null
            label: i18n("Estimated cache savings")
            number: visible ? Format.money(section.totals.cost.cache_savings_usd) : ""
        }
    }
    Text {
        visible: !section.empty && section.totals !== null && section.totals.cost.partial
            && section.totals.cost.usd !== null
        Layout.fillWidth: true
        readonly property string count: section.totals ? Format.tokens(section.totals.cost.unpriced_tokens) : ""
        text: !section.totals ? "" : section.totals.cost.cache_savings_usd === null
            ? i18n("The cost leaves out %1 tokens that have no price.", count)
            : i18n("The cost and the savings leave out %1 tokens that have no price.", count)
        color: Mocha.subtext0
        font.pixelSize: Mocha.smallSize
        wrapMode: Text.WordWrap
    }
}
