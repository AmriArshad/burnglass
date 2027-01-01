pragma ComponentBehavior: Bound
// The Burnglass hourglass, drawn from square blocks on a grid of 7 by 10.
// The sand at the bottom is what is used, the sand at the top is what is left. Both bulbs hold 14
// blocks, so the area of the sand is the true percentage. The falling grain is part of that area.
import QtQuick
import org.kde.kirigami as Kirigami

Item {
    id: glass

    property real percent: 0
    property bool known: true
    property color frameColor
    property color usedColor   // the ember
    property color leftColor   // sand that is still there
    // The size of one block. The glass is 7 blocks wide and 10 high.
    property int block: Math.max(1, Math.floor(Math.min(width / 7, height / 10)))

    property real shown: percent
    property bool settled: false

    // Inner widths, from top to bottom, between the two caps.
    readonly property var rows: [5, 5, 3, 1, 1, 3, 5, 5]

    implicitWidth: block * 7
    implicitHeight: block * 10

    onKnownChanged: Qt.callLater(glass.settle)
    Component.onCompleted: settled = known
    function settle() {
        settled = known;
    }
    Behavior on shown {
        enabled: glass.settled && Kirigami.Units.longDuration > 1
        NumberAnimation {
            duration: Kirigami.Units.longDuration
            easing.type: Easing.OutCubic
        }
    }

    // The grain that is falling: about half a block wide and exactly in the middle. It is there
    // only while the pile below it is at least one block and leaves room for it.
    readonly property int grain: {
        const half = Math.round(block / 2);
        const side = (block - half) % 2 === 0 ? half : half > 1 ? half - 1 : half + 1;
        const falls = known && shown < 75 && 14 * shown / 100 - side * side / (block * block) >= 1;
        return falls ? side : 0;
    }

    // The height in pixels of the sand in a row. Each bulb fills from its lowest row up.
    function sand(row: int): int {
        const pixels = Math.round(share(row) * block);
        // A pixel stays when little is used or little is left.
        return (row === 3 || row === 7) && share(row) > 0 ? Math.max(1, pixels) : pixels;
    }

    // The part of a row that is full, 0 to 1
    function share(row: int): real {
        if (!known) {
            return 0;
        }
        const top = row < 4;
        const last = top ? 3 : 7;
        let below = 0;
        for (let i = row + 1; i <= last; i++) {
            below += rows[i];
        }
        const amount = 14 * (top ? 1 - shown / 100 : shown / 100)
            - (top ? 0 : grain * grain / (block * block));
        return Math.max(0, Math.min(1, (amount - below) / rows[row]));
    }

    Item {
        width: glass.block * 7
        height: glass.block * 10
        x: Math.round((parent.width - width) / 2)
        y: Math.round((parent.height - height) / 2)

        Repeater {
            model: 2
            Rectangle {
                required property int index
                y: index * 9 * glass.block
                width: 7 * glass.block
                height: glass.block
                color: glass.frameColor
            }
        }
        Repeater {
            model: glass.rows

            Item {
                id: line
                required property int index
                required property int modelData
                readonly property int inner: (7 - modelData) / 2
                y: (index + 1) * glass.block
                width: 7 * glass.block
                height: glass.block

                Rectangle {
                    x: (line.inner - 1) * glass.block
                    width: glass.block
                    height: glass.block
                    color: glass.frameColor
                }
                Rectangle {
                    x: (7 - line.inner) * glass.block
                    width: glass.block
                    height: glass.block
                    color: glass.frameColor
                }
                Rectangle {
                    objectName: "sand" + line.index
                    // Less than half a pixel of sand is a small heap, not a full row.
                    readonly property bool heap: Math.round(glass.share(line.index) * glass.block) === 0
                    x: heap ? 3 * glass.block : line.inner * glass.block
                    y: parent.height - height
                    width: heap ? glass.block : line.modelData * glass.block
                    height: glass.sand(line.index)
                    color: line.index < 4 ? glass.leftColor : glass.usedColor
                }
            }
        }
        Rectangle {
            objectName: "grain"
            visible: glass.grain > 0
            x: 3 * glass.block + (glass.block - width) / 2
            y: 5 * glass.block + (glass.block - height) / 2
            width: glass.grain
            height: glass.grain
            color: glass.usedColor
        }
    }
}
