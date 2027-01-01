pragma ComponentBehavior: Bound
// Square steps from zero, one for each column. Plain rectangles, because those stay on whole
// pixels at every scale and follow sizes and colours by themselves.
//   a dot on the ground    used, but without a known price
//   a dot above a step     the step is a lower bound: some of its tokens have no price
//   dots below the ground  the same two, in one row, when the steps are too narrow
//   no ground line         before the history starts
import QtQuick
import QtQuick.Window
import org.kde.kirigami as Kirigami
import "../shared"
import "History.js" as History

Item {
    id: graph

    required property var columns
    required property string unit
    // The marked day, or "" for none. A day and not a place, so that it survives new data.
    property string markedDay: ""

    readonly property int marked: markedDay === "" ? -1
        : columns.findIndex(c => c.from <= markedDay && markedDay <= c.to)
    readonly property int firstKnown: columns.findIndex(c => c.known)
    readonly property real most: History.scaleTop(columns, unit)
    readonly property var dotted: columns.map((c, i) => i).filter(i => columns[i].known
        && (History.value(columns[i], unit) === null || unit === "cost" && columns[i].cost.partial))

    readonly property real pixel: 1 / Screen.devicePixelRatio
    readonly property real slot: columns.length ? width / columns.length : width
    readonly property real gap: slot >= 8 ? snap(2) : slot >= 4 ? snap(1) : 0
    readonly property real block: snap(6)
    readonly property real dot: Math.max(snap(2), Math.min(snap(4), snap(slot / 2)))
    readonly property bool dotsBelow: gap === 0 && dotted.length > 0
    readonly property real ground: height - snap(1) - (dotsBelow ? snap(2) + dot : 0)
    readonly property real scaleY: snap(scale.height + 2)

    function snap(length: real): real {
        return Math.round(length / pixel) * pixel;
    }
    function edge(index: int): real {
        return snap(index * slot);
    }
    function columnWidth(index: int): real {
        // The last column has no neighbour, so it reaches the end of the ground line.
        return Math.max(pixel, edge(index + 1) - edge(index) - (index < columns.length - 1 ? gap : 0));
    }
    // Use is never drawn as nothing.
    function columnHeight(index: int): real {
        // Steps and dots of a longer period live a moment longer than its data.
        const amount = index < columns.length ? History.value(columns[index], unit) || 0 : 0;
        return amount > 0 ? Math.max(pixel, snap(amount / most * (ground - scaleY))) : 0;
    }

    function markAt(x: real) {
        const index = Math.max(0, Math.min(columns.length - 1, Math.floor(x / slot)));
        // Rounding moves an edge by up to half a pixel. Believe what is drawn.
        const shown = index > 0 && x < edge(index) ? index - 1
            : index < columns.length - 1 && x >= edge(index + 1) ? index + 1 : index;
        markedDay = columns[shown].to;
    }
    function markIndex(index: int) {
        if (firstKnown >= 0) {
            markedDay = columns[Math.max(firstKnown, Math.min(columns.length - 1, index))].to;
        }
    }

    implicitHeight: Kirigami.Units.gridUnit * 6

    // With the focus from the keyboard, the lines at the top and the ground are bright.
    property bool clicked: false
    readonly property bool keyboard: activeFocus && !clicked

    activeFocusOnTab: true
    // Not when the drop-down closes: `focus` then stays, and `activeFocus` comes back with it.
    onFocusChanged: clicked = clicked && focus
    onActiveFocusChanged: {
        if (!activeFocus && !pointer.hovered) {
            markedDay = "";
        }
    }
    Keys.onPressed: event => {
        clicked = false;
        const end = columns.length - 1;
        const to = {
            [Qt.Key_Left]: marked < 0 ? end : marked - 1,
            [Qt.Key_Right]: marked < 0 ? end : marked + 1,
            [Qt.Key_Home]: 0,
            [Qt.Key_End]: end
        }[event.key];
        if (to !== undefined) {
            markIndex(to);
            event.accepted = true;
        } else if (event.key === Qt.Key_Escape && marked >= 0) {
            markedDay = "";  // the next Escape closes the drop-down
            event.accepted = true;
        }
    }

    HoverHandler {
        id: pointer
        // Plasma also tells where a pointer is that did not move. That must not undo a key.
        property real last: -1
        onPointChanged: {
            if (hovered && point.position.x !== last) {
                last = point.position.x;
                graph.markAt(last);
            }
        }
        onHoveredChanged: {
            if (!hovered) {
                last = -1;
                graph.markedDay = "";
            }
        }
    }
    TapHandler {
        onTapped: event => {
            graph.markAt(event.position.x);  // a finger does not hover
            graph.clicked = true;
            graph.forceActiveFocus(Qt.MouseFocusReason);
        }
    }

    Text {
        id: scale
        objectName: "scale"
        visible: graph.most > 0
        anchors.right: parent.right
        text: visible ? History.scaleText(graph.most, graph.unit) : ""
        textFormat: Text.PlainText
        color: Mocha.overlay1
        font.pixelSize: Mocha.smallSize
        Accessible.ignored: true
    }
    Rectangle {
        objectName: "scaleLine"
        visible: graph.most > 0
        y: graph.scaleY - height
        width: parent.width
        height: graph.snap(1)
        color: graph.keyboard ? Mocha.text : Mocha.line
    }

    Repeater {
        model: graph.columns.length

        Rectangle {
            required property int index
            objectName: "column"
            visible: height > 0
            x: graph.edge(index)
            y: graph.ground - height
            width: graph.columnWidth(index)
            height: graph.columnHeight(index)
            color: Mocha.accent
        }
    }
    // Cuts the steps into blocks, like the bars of the limits.
    Repeater {
        model: Math.max(0, Math.floor((graph.ground - graph.scaleY) / graph.block))

        Rectangle {
            required property int index
            objectName: "cut"
            y: graph.ground - (index + 1) * graph.block
            width: graph.width
            height: graph.snap(1)
            color: Mocha.base
        }
    }
    Repeater {
        model: graph.dotted

        Rectangle {
            required property int modelData
            objectName: "dot"
            x: graph.edge(modelData) + graph.snap((graph.columnWidth(modelData) - width) / 2)
            y: graph.dotsBelow ? graph.height - height
                : graph.ground - graph.columnHeight(modelData) - height - graph.snap(2)
            width: Math.min(graph.dot, graph.columnWidth(modelData))
            height: graph.dot
            color: Mocha.subtext0
        }
    }
    Rectangle {
        objectName: "ground"
        visible: graph.firstKnown >= 0
        x: graph.edge(Math.max(0, graph.firstKnown))
        y: graph.ground
        width: parent.width - x
        height: graph.snap(1)
        color: graph.keyboard ? Mocha.text : Mocha.surface2
    }
    Rectangle {
        objectName: "marker"
        visible: graph.marked >= 0
        x: graph.marked >= 0 ? graph.edge(graph.marked)
            + graph.snap((graph.columnWidth(graph.marked) - width) / 2) : 0
        y: graph.scaleY - graph.snap(1)
        width: graph.snap(1)
        height: graph.ground + graph.snap(1) - y
        color: Mocha.text
    }
}
