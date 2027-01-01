pragma ComponentBehavior: Bound
// A few words in a row, of which one is chosen. The chosen one is peach, bold and has a line
// under it, and with the focus from the keyboard also one above it. One stop for the Tab key; the arrow keys choose.
import QtQuick
import org.kde.kirigami as Kirigami
import "../shared"

Row {
    id: row

    // [{value, text}]
    required property var choices
    required property string current
    property string name
    signal chosen(string value)

    function step(by: int) {
        clicked = false;
        const at = choices.findIndex(choice => choice.value === current) + by;
        if (at >= 0 && at < choices.length) {
            chosen(choices[at].value);
        }
    }

    spacing: Math.round(Kirigami.Units.largeSpacing * 1.5)

    // A click gives the focus too, but needs no sign for it.
    property bool clicked: false
    readonly property bool keyboard: activeFocus && !clicked

    activeFocusOnTab: true
    // Not when the drop-down closes: `focus` then stays, and `activeFocus` comes back with it.
    onFocusChanged: clicked = clicked && focus
    Keys.onLeftPressed: step(-1)
    Keys.onRightPressed: step(1)

    Accessible.role: Accessible.PageTabList
    Accessible.name: name

    Repeater {
        model: row.choices

        Item {
            id: choice
            required property var modelData
            readonly property bool current: modelData.value === row.current

            objectName: "choice-" + modelData.value
            implicitWidth: Math.ceil(bold.advanceWidth)
            implicitHeight: Math.round(Mocha.textSize * 2)

            Accessible.role: Accessible.PageTab
            Accessible.name: modelData.text
            Accessible.selectable: true
            Accessible.selected: current
            Accessible.onPressAction: row.chosen(modelData.value)

            // Keeps the place of the bold form, so that nothing moves.
            TextMetrics {
                id: bold
                font.family: label.font.family
                font.pixelSize: label.font.pixelSize
                font.bold: true
                text: choice.modelData.text
            }
            Text {
                id: label
                anchors.verticalCenter: parent.verticalCenter
                text: choice.modelData.text
                textFormat: Text.PlainText
                color: choice.current ? Mocha.accent : pointer.hovered ? Mocha.text : Mocha.subtext0
                font.pixelSize: Mocha.textSize
                font.bold: choice.current
                Accessible.ignored: true
            }
            Rectangle {
                objectName: "underline"
                visible: choice.current
                anchors.bottom: parent.bottom
                width: parent.width
                height: 2
                color: Mocha.accent
            }
            Rectangle {
                objectName: "focus"
                visible: choice.current && row.keyboard
                width: parent.width
                height: 2
                color: Mocha.text
            }
            HoverHandler {
                id: pointer
            }
            TapHandler {
                // A little more than the word itself
                margin: Math.floor(row.spacing / 2)
                onTapped: {
                    row.clicked = true;
                    row.forceActiveFocus(Qt.MouseFocusReason);
                    row.chosen(choice.modelData.value);
                }
            }
        }
    }
}
