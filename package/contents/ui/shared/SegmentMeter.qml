pragma ComponentBehavior: Bound
// The chunky energy bar. The panel and the drop-down use the same one, with their own colours.
//   normal    full blocks, then dim blocks
//   reached   the blocks melt into one solid bar, so that it does not depend on colour
//   old       half-height blocks: the reading is stale
//   unknown   a small dot in each place. Zero percent is a row of dim blocks, never dots.
import QtQuick
import org.kde.kirigami as Kirigami

Item {
    id: meter

    property real percent: 0
    property bool known: true
    property bool old: false
    property int segments: 10
    property color fillColor
    property color trackColor
    property int gap: Math.max(1, Math.round(height / 5))

    // What is drawn. It follows `percent`, with a short movement when a known value changes.
    property real shown: percent
    property bool settled: false
    readonly property bool full: known && percent >= 100

    implicitWidth: 100
    implicitHeight: 8

    // The first value is simply there. Later ones move, unless the system turned animations off.
    onKnownChanged: Qt.callLater(meter.settle)
    Component.onCompleted: settled = known
    function settle() {
        settled = known;
    }
    Behavior on shown {
        enabled: meter.settled && Kirigami.Units.longDuration > 1
        NumberAnimation {
            duration: Kirigami.Units.longDuration
            easing.type: Easing.OutCubic
        }
    }

    // The left edge of block `index`, on whole pixels.
    function edge(index: int): int {
        return Math.round(index * (width + gap) / segments);
    }

    // The filled width of a block. Something is never drawn as nothing, nor 99% as full.
    function filled(index: int, blockWidth: int): int {
        const part = Math.max(0, Math.min(1, shown / 100 * segments - index));
        const pixels = Math.round(part * blockWidth);
        if (index === 0 && shown > 0) {
            return Math.max(1, pixels);
        }
        return index === segments - 1 && shown < 100 ? Math.min(blockWidth - 1, pixels) : pixels;
    }

    Repeater {
        model: meter.segments

        Item {
            id: block
            required property int index
            x: meter.edge(index)
            width: Math.max(1, meter.edge(index + 1) - meter.gap - x)
            height: meter.height

            Rectangle {
                objectName: "track"
                visible: !meter.full  // a fill that lets light through would show the gaps
                readonly property int dot: Math.max(1, Math.round(Math.min(block.width, block.height) / 2))
                x: Math.floor((parent.width - width) / 2)
                y: meter.known ? parent.height - height : Math.floor((parent.height - height) / 2)
                width: meter.known ? parent.width : dot
                height: !meter.known ? dot : meter.old ? Math.ceil(parent.height / 2) : parent.height
                color: meter.trackColor
            }
            Rectangle {
                objectName: "fill"
                visible: meter.known && !meter.full
                y: parent.height - height
                width: meter.known ? meter.filled(block.index, block.width) : 0
                height: meter.old ? Math.ceil(parent.height / 2) : parent.height
                color: meter.fillColor
            }
        }
    }
    Rectangle {
        objectName: "solid"
        visible: meter.full
        width: parent.width
        y: parent.height - height
        height: meter.old ? Math.ceil(parent.height / 2) : parent.height
        color: meter.fillColor
    }
}
