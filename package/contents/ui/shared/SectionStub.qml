// Stands in for a drop-down section until its feature is built. Remove it after feature 9.
import QtQuick
import QtQuick.Layouts

ColumnLayout {
    property string title
    property string detail

    spacing: 0

    Text {
        Layout.fillWidth: true
        text: parent.title
        textFormat: Text.PlainText
        color: Mocha.text
        font.pixelSize: Mocha.textSize
        font.bold: true
    }
    Text {
        Layout.fillWidth: true
        text: parent.detail
        textFormat: Text.PlainText
        color: Mocha.subtext0
        font.pixelSize: Mocha.smallSize
        wrapMode: Text.WordWrap
    }
}
