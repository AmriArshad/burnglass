pragma ComponentBehavior: Bound
// The Burnglass hourglass, drawn from square blocks on a grid of 7 by 10.
// The sand at the bottom is what is used, the sand at the top is what is left. Both bulbs hold 14
// blocks, so the area of the sand is the true percentage.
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
        enabled: glass.settled && Kirigami.Units.longDuration > 0
        NumberAnimation {
            duration: Kirigami.Units.longDuration
            easing.type: Easing.OutCubic
        }
    }

    // The height in pixels of the sand in a row. Each bulb fills from its lowest row up.
    function sand(row: int): int {
        if (!known) {
            return 0;
        }
        const top = row < 4;
        const last = top ? 3 : 7;
        let below = 0;
        for (let i = row + 1; i <= last; i++) {
            below += rows[i];
        }
        const amount = 14 * (top ? 1 - shown / 100 : shown / 100);
        const part = Math.max(0, Math.min(1, (amount - below) / rows[row]));
        const pixels = Math.round(part * block);
        // A pixel stays when little is used or little is left.
        return row === last && part > 0 ? Math.max(1, pixels) : pixels;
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
                    x: line.inner * glass.block
                    y: parent.height - height
                    width: line.modelData * glass.block
                    height: glass.sand(line.index)
                    color: line.index < 4 ? glass.leftColor : glass.usedColor
                }
            }
        }
        // The grain that is falling, while there is sand on both sides and room for it.
        Rectangle {
            objectName: "grain"
            visible: glass.known && glass.shown > 0 && glass.shown < 75
            x: 3 * glass.block
            y: 5 * glass.block
            width: glass.block
            height: glass.block
            color: glass.usedColor
        }
    }
}
