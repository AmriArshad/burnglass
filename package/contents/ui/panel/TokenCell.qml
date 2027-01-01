// Today's tokens in the panel. It has no bar, because no plan has a daily limit.
import QtQuick
import org.kde.kirigami as Kirigami
import "../shared"

Item {
    id: cell

    property string text
    property bool old: false
    property bool stacked: false
    property real numberSize: 16
    property real labelSize: 10
    property int gap: 3
    property int fixedWidth: 0
    property int below: 0
    // Where the number stands, counted from the top
    readonly property int line: implicitHeight - below

    readonly property int labelGap: Math.max(gap, Math.round(labelSize * 0.3))

    implicitWidth: fixedWidth > 0 ? fixedWidth
        : stacked ? Math.max(label.implicitWidth, number.implicitWidth)
        : label.implicitWidth + Math.round(numberSize / 3) + number.implicitWidth
    implicitHeight: (stacked ? label.implicitHeight + labelGap : 0) + number.implicitHeight + below

    Figure {
        id: label
        y: cell.stacked ? 0 : number.height - height
        // In the narrowest panels the small text also needs the pixel on each side.
        x: cell.fixedWidth > 0 ? -1 : 0
        width: cell.fixedWidth > 0 ? parent.width + 2 : cell.stacked ? parent.width : implicitWidth
        horizontalAlignment: cell.fixedWidth > 0 ? Text.AlignHCenter : Text.AlignLeft
        text: i18nc("tokens used today, very short", "today")
        color: Kirigami.Theme.textColor
        opacity: 0.75
        size: cell.labelSize
        fit: cell.fixedWidth > 0 ? width : 0
    }
    Figure {
        id: number
        y: cell.stacked ? label.height + cell.labelGap : 0
        x: cell.stacked ? 0 : parent.width - width
        width: cell.stacked ? parent.width : implicitWidth
        horizontalAlignment: cell.fixedWidth > 0 ? Text.AlignHCenter : Text.AlignLeft
        text: cell.text
        reserve: cell.fixedWidth > 0 ? "" : "99.9M"
        color: Kirigami.Theme.textColor
        opacity: cell.old ? 0.65 : 1
        size: cell.numberSize
        fit: cell.fixedWidth  // in a narrow panel a longer number gets smaller instead of cut
        weight: Font.Medium
    }
}
