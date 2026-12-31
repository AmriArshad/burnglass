// A number or a short label that is as tall as its digits, without the empty space that a font
// keeps above and below. With `reserve` it keeps the width of the longest text it will ever show,
// so that nothing beside it moves when the number changes.
import QtQuick
import org.kde.kirigami as Kirigami

Item {
    id: figure

    property alias text: label.text
    property alias color: label.color
    property alias horizontalAlignment: label.horizontalAlignment
    property string family: Kirigami.Theme.defaultFont.family
    property int weight: Font.Normal
    property real size: 16
    // A text that is wider than this gets smaller. 0: no limit.
    property real fit: 0
    property string reserve: ""
    // The heaviest weight that it will ever have
    property int reserveWeight: weight
    readonly property int fittedSize: Math.max(6, Math.floor(fit > 0 && hundred.advanceWidth > 0
        ? Math.min(size, 0.96 * fit / hundred.advanceWidth * 100) : size))  // small text is a bit wider than its share

    // Measured on a "0", so that figures of one size always share a baseline.
    implicitHeight: Math.ceil(-digit.tightBoundingRect.y)
    implicitWidth: Math.ceil(Math.max(label.implicitWidth, slot.advanceWidth))
    baselineOffset: height

    TextMetrics {
        id: hundred
        font.family: figure.family
        font.weight: figure.weight
        font.pixelSize: 100
        text: figure.text
    }
    TextMetrics {
        id: digit
        font.family: figure.family
        font.weight: figure.weight
        font.pixelSize: figure.fittedSize
        text: "0"
    }
    TextMetrics {
        id: slot
        font.family: figure.family
        font.weight: figure.reserveWeight
        font.pixelSize: figure.fittedSize
        text: figure.reserve
    }
    Text {
        id: label
        width: parent.width
        y: parent.height - baselineOffset
        textFormat: Text.PlainText
        elide: Text.ElideRight
        maximumLineCount: 1
        font.family: figure.family
        font.weight: figure.weight
        font.pixelSize: figure.fittedSize
        font.features: ({ tnum: 1 })
        Accessible.ignored: true  // the parts of a meter are read out as one sentence
    }
}
