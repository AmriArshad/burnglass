// The one thing to do next, as a solid block. Everything else is a TextButton.
import QtQuick
import QtQuick.Controls as Controls
import "../shared"

Controls.AbstractButton {
    id: button

    // The work has started. The button keeps its place and the focus, and does nothing.
    property bool busy: false

    readonly property bool lit: !busy && (hovered || down)

    verticalPadding: Mocha.gap
    horizontalPadding: 2 * Mocha.gap
    activeFocusOnTab: true
    Accessible.role: Accessible.Button
    Accessible.name: text
    Keys.onReturnPressed: click()
    Keys.onEnterPressed: click()

    contentItem: Text {
        text: button.text
        color: button.busy ? Mocha.subtext0 : Mocha.base
        font.pixelSize: Mocha.textSize
        font.bold: true
        horizontalAlignment: Text.AlignHCenter
        elide: Text.ElideRight
    }
    background: Rectangle {
        color: button.busy ? Mocha.surface0 : button.lit ? Mocha.rosewater : Mocha.accent

        // Keyboard focus, a little outside, so that it shows around the block
        Rectangle {
            visible: button.visualFocus
            anchors.fill: parent
            anchors.margins: -3
            color: "transparent"
            border.width: 1
            border.color: Mocha.text
        }
    }
    HoverHandler {
        cursorShape: button.busy ? Qt.ArrowCursor : Qt.PointingHandCursor
    }
}
