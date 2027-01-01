// One limit in the panel: a short label, the percent and the energy bar.
// Low panels put the label beside the number, high and vertical ones put it above.
import QtQuick
import org.kde.kirigami as Kirigami
import "../shared"

Item {
    id: cell

    // From PanelSummary, or null when there is nothing to show
    property var limit: null
    property bool pressing: false
    property bool old: false
    property bool stacked: false
    // In a narrow panel the percent sign costs the digits a third of their size.
    property bool sign: true
    property real numberSize: 16
    property real labelSize: 10
    property int meterHeight: 4
    property int gap: 3
    // The bar's width in a vertical panel; elsewhere it is as wide as the text above it.
    property int fixedWidth: 0

    // Room for the tail of a "y"
    readonly property int labelGap: Math.max(gap, Math.round(labelSize * 0.3))
    readonly property bool known: limit !== null && limit.percent !== null
    readonly property string level: limit ? limit.level : "normal"
    readonly property color levelColor: level === "reached" ? Kirigami.Theme.negativeTextColor
        : level === "near" ? Kirigami.Theme.neutralTextColor : Kirigami.Theme.positiveTextColor

    implicitWidth: fixedWidth > 0 ? fixedWidth
        : stacked ? Math.max(label.implicitWidth, number.implicitWidth)
        : label.implicitWidth + Math.round(numberSize / 3) + number.implicitWidth
    implicitHeight: (stacked ? label.implicitHeight + labelGap : 0) + number.implicitHeight + gap + meterHeight

    Figure {
        id: label
        // The mark stays in reserve, so that nothing moves when a limit becomes nearly used.
        readonly property string mark: cell.limit ? cell.limit.label + "!" : ""
        y: cell.stacked ? 0 : number.height - height
        // In the narrowest panels the small text also needs the pixel on each side.
        x: cell.fixedWidth > 0 ? -1 : 0
        width: cell.fixedWidth > 0 ? parent.width + 2 : cell.stacked ? parent.width : implicitWidth
        horizontalAlignment: cell.fixedWidth > 0 ? Text.AlignHCenter : Text.AlignLeft
        text: !cell.limit ? "" : cell.level === "normal" || cell.old ? cell.limit.label : mark
        reserve: cell.fixedWidth > 0 ? "" : mark
        reserveWeight: Font.Bold
        color: Kirigami.Theme.textColor
        opacity: cell.level === "normal" || cell.old ? 0.75 : 1
        size: cell.labelSize
        fit: cell.fixedWidth > 0 ? width : 0
        weight: cell.level === "normal" || cell.old ? Font.Normal : Font.Bold
    }
    Figure {
        id: number
        y: cell.stacked ? label.height + cell.labelGap : 0
        x: cell.stacked ? 0 : parent.width - width
        width: cell.stacked ? parent.width : implicitWidth
        horizontalAlignment: cell.fixedWidth > 0 ? Text.AlignHCenter : cell.stacked ? Text.AlignLeft : Text.AlignRight
        text: !cell.known ? "–" : cell.sign ? Format.percent(cell.limit.percent)
            : Format.percent(cell.limit.percent).slice(0, -1)
        reserve: cell.fixedWidth > 0 ? "" : "100%"
        reserveWeight: Font.Black
        color: Kirigami.Theme.textColor
        opacity: !cell.known || cell.old ? 0.65 : 1
        size: cell.numberSize
        fit: cell.fixedWidth
        weight: cell.pressing && !cell.old ? Font.Black : Font.Medium
    }
    SegmentMeter {
        anchors.bottom: parent.bottom
        width: parent.width
        height: cell.meterHeight
        segments: width >= 48 ? 10 : 5
        known: cell.known
        percent: cell.known ? cell.limit.percent : 0
        old: cell.old
        fillColor: cell.old ? Qt.alpha(Kirigami.Theme.textColor, 0.7) : cell.levelColor
        trackColor: Qt.alpha(Kirigami.Theme.textColor, cell.known ? 0.22 : 0.5)
    }
}
