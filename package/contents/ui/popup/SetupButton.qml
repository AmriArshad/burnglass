// A button of the setup part: a solid block for the one thing to do next, words for the rest.
import QtQuick
import QtQuick.Controls as Controls
import org.kde.kirigami as Kirigami
import "../shared"

Controls.AbstractButton {
    id: button

    // Not the next step, but possible: underlined words without a block
    property bool quiet: false
    // The work has started. The button keeps its place and the focus, and does nothing.
    property bool busy: false

    signal pressedByUser()
    onClicked: {
        if (!busy) {
            pressedByUser();
        }
    }

    readonly property bool lit: !busy && (hovered || down)

    topPadding: quiet ? Kirigami.Units.smallSpacing : Mocha.gap
    bottomPadding: topPadding
    leftPadding: quiet ? Kirigami.Units.smallSpacing : 2 * Mocha.gap
    rightPadding: leftPadding
    activeFocusOnTab: true
    Accessible.role: Accessible.Button
    Accessible.name: text
    Keys.onReturnPressed: click()
    Keys.onEnterPressed: click()

    contentItem: Text {
        text: button.text
        color: !button.quiet ? button.busy ? Mocha.subtext0 : Mocha.base
            : button.busy ? Mocha.subtext0 : button.lit ? Mocha.text : Mocha.accent
        font.pixelSize: button.quiet ? Mocha.smallSize : Mocha.textSize
        font.bold: true
        font.underline: button.quiet && !button.busy
        horizontalAlignment: Text.AlignHCenter
        elide: Text.ElideRight
    }
    background: Rectangle {
        color: button.quiet ? "transparent" : button.busy ? Mocha.surface0 : button.lit ? Mocha.rosewater : Mocha.accent

        // Keyboard focus, a little outside, so that it also shows around a solid block
        Rectangle {
            visible: button.visualFocus
            anchors.fill: parent
            anchors.margins: button.quiet ? 0 : -3
            color: "transparent"
            border.width: 1
            border.color: Mocha.text
        }
    }
    HoverHandler {
        cursorShape: button.busy ? Qt.ArrowCursor : Qt.PointingHandCursor
    }
}
