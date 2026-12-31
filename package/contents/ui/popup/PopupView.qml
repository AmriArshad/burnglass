// The drop-down's frame: heading, the sections in order, and one quiet line at the end.
// Each section is its own file. A section gets the backend and sets its own height.
import QtQuick
import QtQuick.Controls as Controls
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import "../shared"

Rectangle {
    id: popup

    required property Backend backend

    readonly property var reply: backend.reply
    readonly property string setup: reply ? reply.setup : ""

    color: Mocha.base
    radius: Kirigami.Units.cornerRadius

    // Controls inside take their colours from here, not from the Plasma theme.
    Kirigami.Theme.inherit: false
    Kirigami.Theme.textColor: Mocha.text
    Kirigami.Theme.backgroundColor: Mocha.base
    Kirigami.Theme.highlightColor: Mocha.accent

    Layout.minimumWidth: Kirigami.Units.gridUnit * 22
    Layout.minimumHeight: Kirigami.Units.gridUnit * 12
    Layout.preferredWidth: Kirigami.Units.gridUnit * 28
    Layout.preferredHeight: Math.min(content.implicitHeight + 2 * Mocha.margin, Kirigami.Units.gridUnit * 42)

    component Separator: Rectangle {
        Layout.fillWidth: true
        implicitHeight: 1
        color: Mocha.line
    }

    Controls.ScrollView {
        id: scroll
        anchors.fill: parent
        anchors.margins: Mocha.margin
        contentWidth: availableWidth

        ColumnLayout {
            id: content
            width: scroll.availableWidth
            spacing: Mocha.gap

            RowLayout {
                Layout.fillWidth: true

                Text {
                    text: "Burnglass"
                    color: Mocha.accent
                    font.pixelSize: Mocha.titleSize
                    font.bold: true
                }
                Text {
                    visible: popup.reply !== null && popup.reply.sample !== null
                    text: i18n("Sample data")
                    color: Mocha.yellow
                    font.pixelSize: Mocha.smallSize
                }
                Item {
                    Layout.fillWidth: true
                }
                Text {
                    visible: popup.reply !== null
                    text: popup.reply ? Format.age(popup.reply.limits.read_at, popup.backend.now) : ""
                    color: popup.reply && Format.isStale(popup.reply.limits, popup.backend.now)
                        ? Mocha.yellow : Mocha.subtext0
                    font.pixelSize: Mocha.smallSize
                }
            }

            Repeater {
                model: popup.backend.problems

                Text {
                    required property var modelData
                    Layout.fillWidth: true
                    text: modelData.message
                    textFormat: Text.PlainText
                    color: Mocha.yellow
                    font.pixelSize: Mocha.smallSize
                    wrapMode: Text.WordWrap
                }
            }

            Separator {}
            SetupView {
                Layout.fillWidth: true
                visible: popup.setup !== "" && popup.setup !== "ready"
                backend: popup.backend
            }
            LimitsSection {
                Layout.fillWidth: true
                // The last good reading stays, with its age, also after a sign-out.
                visible: popup.setup === "ready" || popup.reply !== null && popup.reply.limits.meters.length > 0
                backend: popup.backend
            }
            Separator {}
            HistorySection {
                Layout.fillWidth: true
                backend: popup.backend
            }
            Separator {}
            TotalsSection {
                Layout.fillWidth: true
                backend: popup.backend
            }
            Separator {}
            ModelsSection {
                Layout.fillWidth: true
                backend: popup.backend
            }
            Separator {}
            Text {
                Layout.fillWidth: true
                text: i18n("The history counts Claude Code on this computer only. The limits count everything you do with Claude.")
                color: Mocha.overlay1
                font.pixelSize: Mocha.smallSize
                wrapMode: Text.WordWrap
            }
        }
    }
}
