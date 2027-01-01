pragma ComponentBehavior: Bound
// The drop-down's frame: heading, what is wrong, the sections in order, and one quiet line.
// Each section is its own file. A section gets the backend and sets its own height.
import QtQuick
import QtQuick.Layouts
import QtQuick.Templates as T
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

    // The setup part says itself what is wrong with the limits.
    readonly property var problems: backend.problems.filter(p =>
        !(setupView.explains && p.source === "limits"))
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

    // As high as the content, up to a limit. It is also the lowest and the highest height, for two
    // reasons. Plasma saves the height when the drop-down closes, and after the next start it uses
    // that one, however small or large it was. And on Wayland the answer to an older size can arrive
    // after a newer one was asked for, and the window takes it: too low for a history that has just
    // arrived, or with an empty area below when there turned out to be none.
    readonly property int wantedHeight: Math.min(content.implicitHeight + 2 * Mocha.margin,
        Kirigami.Units.gridUnit * 46, Screen.height > 0 ? Math.floor(Screen.height * 0.9) : Infinity)
    property int asked: 0
    onWantedHeightChanged: asked = 0
    onHeightChanged: {
        // Another height can only be such an old answer. Any change of the layout makes Plasma ask
        // again. Not for ever: a screen can really be too low.
        if (Window.window && Window.window.visible && height > 0 && height !== wantedHeight && asked < 4) {
            Qt.callLater(popup.askAgain);
        }
    }
    function askAgain() {
        if (height !== wantedHeight) {
            asked++;
        }
    }

    // Both grow with a large font.
    Layout.minimumWidth: Math.max(Kirigami.Units.gridUnit * 22, Mocha.textSize * 30)
    Layout.minimumHeight: wantedHeight - asked % 2
    Layout.maximumHeight: wantedHeight - asked % 2
    Layout.preferredWidth: Math.max(Kirigami.Units.gridUnit * 28, Mocha.textSize * 36)
    Layout.preferredHeight: wantedHeight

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

        // Without the desktop's style, which is round and covers the content.
        T.ScrollBar.vertical: T.ScrollBar {
            id: bar
            visible: flick.interactive
            width: Mocha.margin
            padding: Math.floor((Mocha.margin - 6) / 2)
            minimumSize: 0.1
            contentItem: Rectangle {
                color: bar.hovered || bar.pressed ? Mocha.overlay1 : Mocha.surface2
            }
        }

        ColumnLayout {
            id: content
            width: flick.width - Mocha.margin
            spacing: Mocha.gap

            GridLayout {
                id: heading
                // The age gets a line of its own before any of it is cut.
                readonly property bool oneLine: title.implicitWidth + age.implicitWidth + 2 * Mocha.gap
                    + (sample.visible ? sample.implicitWidth : 0) <= width
                Layout.fillWidth: true
                columnSpacing: Mocha.gap
                rowSpacing: 0

                Text {
                    id: title
                    Layout.row: 0
                    Layout.column: 0
                    text: "Burnglass"
                    color: Mocha.accent
                    font.pixelSize: Mocha.titleSize
                    font.bold: true
                    Accessible.role: Accessible.Heading
                }
                Text {
                    id: sample
                    Layout.row: 0
                    Layout.column: 1
                    Layout.alignment: Qt.AlignBaseline
                    visible: popup.reply !== null && popup.reply.sample !== null
                    text: i18n("Sample data")
                    color: Mocha.yellow
                    font.pixelSize: Mocha.smallSize
                }
                Text {
                    id: age
                    objectName: "age"
                    Layout.row: heading.oneLine ? 0 : 1
                    Layout.column: heading.oneLine ? 2 : 0
                    Layout.columnSpan: heading.oneLine ? 1 : 3
                    Layout.fillWidth: true
                    Layout.alignment: Qt.AlignBaseline
                    visible: text !== ""
                    horizontalAlignment: heading.oneLine ? Text.AlignRight : Text.AlignLeft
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
                busy: popup.backend.running.includes("limits")
                text: busy ? i18n("Reading the limits…") : i18n("Read the limits again")
                onClicked: {
                    if (!busy) {
                        popup.backend.checkLimitsNow();
                    }
                }
            }

            Separator {
                visible: setupView.visible
            }
            SetupView {
                id: setupView
                Layout.fillWidth: true
                visible: needed
                backend: popup.backend
            }
            Separator {
                visible: limitsSection.visible
            }
            LimitsSection {
                id: limitsSection
                Layout.fillWidth: true
                // The last good reading stays, with its age, also after a sign-out.
                visible: popup.setup === "" || popup.reply.limits.meters.length > 0
                    || popup.setup === "ready" && !setupView.explains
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
