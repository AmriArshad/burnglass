// A small button in words. The line under it, not only the colour, says that it can be pressed.
import QtQuick
import QtQuick.Controls as Controls
import org.kde.kirigami as Kirigami
import "../shared"

Controls.AbstractButton {
    id: button

    // The work has started: stays where it is and keeps the focus, but is no link now.
    property bool busy: false

    padding: Kirigami.Units.smallSpacing
    activeFocusOnTab: true
    Accessible.role: Accessible.Button
    Accessible.name: text
    Keys.onReturnPressed: click()
    Keys.onEnterPressed: click()

    contentItem: Text {
        text: button.text
        color: button.busy ? Mocha.subtext0 : button.hovered || button.down ? Mocha.text : Mocha.accent
        font.pixelSize: Mocha.smallSize
        font.bold: true
        font.underline: !button.busy
    }
    background: Rectangle {
        color: "transparent"
        border.width: button.visualFocus ? 1 : 0
        border.color: Mocha.accent
    }
    HoverHandler {
        cursorShape: !button.busy ? Qt.PointingHandCursor : Qt.ArrowCursor
    }
}
