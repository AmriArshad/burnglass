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
    component Filler: Item {
        Layout.fillWidth: true
    }

    Text {
        visible: section.empty
        Layout.fillWidth: true
        text: i18n("No replies in this period.")
        color: Mocha.subtext0
        font.pixelSize: Mocha.textSize
        wrapMode: Text.WordWrap
    }

    RowLayout {
        visible: !section.empty
        spacing: Kirigami.Units.smallSpacing

        Repeater {
            id: columns
            model: section.types
            RowLayout {
                id: column
                required property var modelData
                readonly property real count: section.totals
                    ? modelData.parts.reduce((sum, part) => sum + section.totals.tokens[part], 0) : 0
                spacing: 0
                Total {
                    label: column.modelData.label
                    number: Format.tokens(column.count)
                    spokenNumber: i18n("%1 tokens", Format.exact(column.count))
                    swatches: column.modelData.parts
                }
                Filler {}
            }
        }
        Total {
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

    RowLayout {
        id: figures
        visible: !section.empty
        Layout.topMargin: Kirigami.Units.smallSpacing
        spacing: 2 * Mocha.gap

        // The second number stands below the third type, when there is room.
        readonly property Item third: columns.count > 2 ? columns.itemAt(2) : null
        readonly property real half: third ? third.x - spacing : 0

        // The heading of the history has the one, so this has the other.
        Total {
            visible: section.unit !== "cost"
            Layout.fillWidth: false
            Layout.minimumWidth: figures.half
            label: section.totals && section.totals.cost.partial ? i18n("Estimated cost, partial") : i18n("Estimated cost")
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
        Filler {}
    }
    Text {
        visible: !section.empty && section.totals !== null && section.totals.cost.partial
            && section.totals.cost.usd !== null
        Layout.fillWidth: true
        text: section.totals ? i18n("The cost leaves out %1 tokens that have no price.",
            Format.tokens(section.totals.cost.unpriced_tokens)) : ""
        color: Mocha.subtext0
        font.pixelSize: Mocha.smallSize
        wrapMode: Text.WordWrap
    }
}
