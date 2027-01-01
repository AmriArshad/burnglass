pragma ComponentBehavior: Bound
// The drop-down's frame: heading, what is wrong, the sections in order, and one quiet line.
// Each section is its own file. A section gets the backend and sets its own height.
import QtQuick
import QtQuick.Controls as Controls
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import "../shared"

Rectangle {
    id: popup

    required property Backend backend
    signal closeRequested()

    readonly property var reply: backend.reply
    readonly property string setup: reply ? reply.setup : ""
    readonly property bool stale: reply !== null && Format.isStale(reply.limits, backend.now)
    readonly property var prices: backend.history ? backend.history.prices : null

    // The setup part says these two itself.
    readonly property var problems: backend.problems.filter(p =>
        !(setupView.visible && (p.code === "claude_missing" || p.code === "signed_out")))
    // A server that said "not yet" is not asked again at once.
    readonly property bool canRetry: "limits" in backend.failures
        || problems.some(p => p.source === "limits" && p.code !== "rate_limited")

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

    focus: true
    Keys.onPressed: event => {
        const page = flick.height * 0.9;
        const steps = {
            [Qt.Key_Down]: Kirigami.Units.gridUnit * 2,
            [Qt.Key_Up]: -Kirigami.Units.gridUnit * 2,
            [Qt.Key_PageDown]: page,
            [Qt.Key_Space]: page,
            [Qt.Key_PageUp]: -page,
            [Qt.Key_Home]: -content.height,
            [Qt.Key_End]: content.height
        };
        if (event.key === Qt.Key_Escape) {
            popup.closeRequested();
        } else if (event.key in steps) {
            popup.scrollTo(flick.contentY + steps[event.key]);
        } else {
            return;
        }
        event.accepted = true;
    }

    function scrollTo(y: real) {
        flick.contentY = Math.round(Math.max(0, Math.min(y, flick.contentHeight - flick.height)));
    }

    // What gets the keyboard focus must be on the screen.
    readonly property Item focused: Window.activeFocusItem
    onFocusedChanged: {
        let parent = focused;
        while (parent && parent !== content) {
            parent = parent.parent;
        }
        if (!parent) {
            return;
        }
        const top = focused.mapToItem(content, 0, 0).y;
        if (top < flick.contentY) {
            scrollTo(top - Mocha.gap);
        } else if (top + focused.height > flick.contentY + flick.height) {
            scrollTo(Math.min(top, top + focused.height - flick.height) + Mocha.gap);
        }
    }

    component Separator: Rectangle {
        Layout.fillWidth: true
        Layout.topMargin: Kirigami.Units.smallSpacing
        Layout.bottomMargin: Kirigami.Units.smallSpacing
        implicitHeight: 1
        color: Mocha.line
    }

    Flickable {
        id: flick
        objectName: "scroll"
        anchors.fill: parent
        anchors.margins: Mocha.margin
        anchors.rightMargin: 0  // the scroll bar stands in the margin
        clip: true
        contentHeight: content.implicitHeight
        boundsBehavior: Flickable.StopAtBounds
        interactive: contentHeight > height

        Controls.ScrollBar.vertical: Controls.ScrollBar {
            id: bar
            policy: flick.interactive ? Controls.ScrollBar.AlwaysOn : Controls.ScrollBar.AlwaysOff
            padding: Math.floor((Mocha.margin - 6) / 2)
            contentItem: Rectangle {
                implicitWidth: 6
                color: bar.hovered || bar.pressed ? Mocha.overlay1 : Mocha.surface2
            }
            background: null
        }

        ColumnLayout {
            id: content
            width: flick.width - Mocha.margin
            spacing: Mocha.gap

            RowLayout {
                Layout.fillWidth: true
                spacing: Mocha.gap

                Text {
                    id: title
                    text: "Burnglass"
                    color: Mocha.accent
                    font.pixelSize: Mocha.titleSize
                    font.bold: true
                    Accessible.role: Accessible.Heading
                }
                Text {
                    Layout.alignment: Qt.AlignBaseline
                    visible: popup.reply !== null && popup.reply.sample !== null
                    text: i18n("Sample data")
                    color: Mocha.yellow
                    font.pixelSize: Mocha.smallSize
                }
                Text {
                    objectName: "age"
                    Layout.fillWidth: true
                    Layout.alignment: Qt.AlignBaseline
                    horizontalAlignment: Text.AlignRight
                    text: !popup.reply || popup.reply.limits.read_at === null ? ""
                        : popup.stale ? i18n("Old reading: %1", Format.age(popup.reply.limits.read_at, popup.backend.now))
                        : Format.age(popup.reply.limits.read_at, popup.backend.now)
                    color: popup.stale ? Mocha.text : Mocha.subtext0
                    font.pixelSize: Mocha.smallSize
                    font.bold: popup.stale
                    elide: Text.ElideRight
                }
            }

            Repeater {
                model: popup.problems

                RowLayout {
                    id: problem
                    required property var modelData
                    Layout.fillWidth: true
                    spacing: Mocha.gap

                    Text {
                        Layout.alignment: Qt.AlignTop
                        text: "!"
                        color: Mocha.yellow
                        font.pixelSize: Mocha.textSize
                        font.weight: Font.Black
                        Accessible.ignored: true
                    }
                    Text {
                        objectName: "problem"
                        Layout.fillWidth: true
                        text: problem.modelData.message
                        textFormat: Text.PlainText
                        color: Mocha.text
                        font.pixelSize: Mocha.textSize
                        wrapMode: Text.Wrap
                    }
                }
            }
            TextButton {
                objectName: "retry"
                visible: popup.canRetry
                Layout.leftMargin: -padding
                Layout.topMargin: -padding
                enabled: !popup.backend.running.includes("limits")
                text: enabled ? i18n("Read the limits again") : i18n("Reading the limits…")
                onClicked: popup.backend.checkLimitsNow()
            }

            Separator {
                visible: setupView.visible
            }
            SetupView {
                id: setupView
                Layout.fillWidth: true
                visible: popup.setup !== "" && popup.setup !== "ready"
                backend: popup.backend
            }
            Separator {
                visible: limitsSection.visible
            }
            LimitsSection {
                id: limitsSection
                Layout.fillWidth: true
                // The last good reading stays, with its age, also after a sign-out.
                visible: popup.setup === "" || popup.setup === "ready" || popup.reply.limits.meters.length > 0
                backend: popup.backend
            }
            Separator {
                visible: historySection.visible
            }
            HistorySection {
                id: historySection
                Layout.fillWidth: true
                // Nothing can be said about the history while the script gives no answer at all.
                visible: popup.reply !== null
                backend: popup.backend
            }
            Separator {
                visible: totalsSection.visible
            }
            TotalsSection {
                id: totalsSection
                Layout.fillWidth: true
                backend: popup.backend
                period: historySection.period
                unit: historySection.unit
            }
            Separator {
                visible: modelsSection.visible
            }
            ModelsSection {
                id: modelsSection
                Layout.fillWidth: true
                backend: popup.backend
                period: historySection.period
                unit: historySection.unit
            }
            Separator {}
            Text {
                objectName: "quiet"
                Layout.fillWidth: true
                text: i18n("The history counts Claude Code on this computer only. The limits count everything you do with Claude.")
                    + (popup.prices ? " " + i18n("Cost is an estimate at API list prices of %1, not a bill.",
                        Format.date(popup.prices.date)) : "")
                textFormat: Text.PlainText
                color: Mocha.overlay1
                font.pixelSize: Mocha.smallSize
                wrapMode: Text.WordWrap
            }
        }
    }
}
