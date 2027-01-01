pragma ComponentBehavior: Bound
// The settings window. Plasma gives it the saved values as cfg_ properties, and saves them when
// the user presses Apply or OK. The import works at once.
import QtCore
import QtQuick
import QtQuick.Controls as Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import org.kde.kcmutils as KCM
import org.kde.kirigami as Kirigami
import "../shared"

KCM.SimpleKCM {
    id: page

    property alias cfg_panelSession: session.checked
    property alias cfg_panelWeek: week.checked
    property alias cfg_panelTokens: tokens.checked
    property alias cfg_panelHourglass: hourglass.checked
    property int cfg_limitMinutes

    // Plasma sets a value and a default for every entry in main.xml, and logs an error for
    // each one that is missing here.
    property bool cfg_panelSessionDefault
    property bool cfg_panelWeekDefault
    property bool cfg_panelTokensDefault
    property bool cfg_panelHourglassDefault
    property int cfg_limitMinutesDefault
    property string cfg_sampleState
    property string cfg_sampleStateDefault

    readonly property int shownInPanel: [session, week, tokens, hourglass].filter(box => box.checked).length

    // This window cannot reach the widget's own backend. The widget finds imported days in the
    // archive by itself: with its next scan, and each time the drop-down opens.
    property Backend backend: Backend {
        automatic: false
    }
    readonly property bool importing: backend.running.includes("import-t3")
    onImportingChanged: {
        if (!importing) {
            pause.restart();
        }
    }
    // A short import ends before the second click of a double click. That one must not start
    // another import, whose "nothing new" would replace the real result.
    Timer {
        id: pause
        interval: 1000
    }

    // A settings file that was edited by hand can turn everything off. The panel then shows the
    // hourglass, so say the same here.
    Component.onCompleted: {
        if (shownInPanel === 0) {
            hourglass.checked = true;
        }
    }

    // How the last import ended: {type, text}, or null before the first one and while one runs.
    readonly property var importOutcome: {
        const failure = backend.failures["import-t3"];
        const problems = failure ? [failure] : backend.commandProblems["import-t3"];
        if (importing || !problems) {
            return null;
        }
        const words = problems.map(problem => problem.message);
        if (failure || !backend.importResult) {
            return { type: Kirigami.MessageType.Error, text: words.join(" ") };
        }
        return {
            type: words.length > 0 ? Kirigami.MessageType.Warning : Kirigami.MessageType.Positive,
            text: [importWords(backend.importResult)].concat(words).join(" ")
        };
    }

    function importWords(result: var): string {
        if (result.first_day === null) {
            return i18n("No days were added.");
        }
        const first = dayText(result.first_day);
        const last = dayText(result.last_day);
        const range = first === last ? first : i18nc("first day to last day", "%1 to %2", first, last);
        return result.days_added === 0
            ? i18n("Nothing new: the history already has this import (%1).", range)
            : i18np("%1 day added. The file covers %2.", "%1 days added. The file covers %2.",
                result.days_added, range);
    }

    function dayText(day: string): string {
        const [year, month, date] = day.split("-").map(Number);
        return new Date(year, month - 1, date).toLocaleDateString(Qt.locale(), "d MMM yyyy");
    }

    function minutesText(minutes: int): string {
        return minutes % 60 === 0 ? i18np("%1 hour", "%1 hours", minutes / 60)
            : i18np("%1 minute", "%1 minutes", minutes);
    }

    function pathOf(file: url): string {
        return decodeURIComponent(file.toString().replace(/^file:\/\//, ""));
    }

    component Hint: Controls.Label {
        Layout.fillWidth: true
        Layout.preferredWidth: Kirigami.Units.gridUnit * 20
        Layout.maximumWidth: Kirigami.Units.gridUnit * 24
        wrapMode: Text.WordWrap
        textFormat: Text.PlainText
        font: Kirigami.Theme.smallFont
        opacity: 0.75
    }
    // The last one that is on cannot be turned off, or nothing would be left to click.
    component PanelBox: Controls.CheckBox {
        enabled: !checked || page.shownInPanel > 1
    }

    Kirigami.FormLayout {
        PanelBox {
            id: session
            objectName: "session"
            Kirigami.FormData.label: i18n("Show in the panel:")
            text: i18n("5-hour limit")
        }
        PanelBox {
            id: week
            objectName: "week"
            text: i18n("Weekly limit")
        }
        PanelBox {
            id: tokens
            objectName: "tokens"
            text: i18n("Today's tokens")
        }
        PanelBox {
            id: hourglass
            objectName: "hourglass"
            text: i18n("Hourglass")
        }
        Hint {
            text: i18n("One of them always stays on. A limit that you turn off still appears when it is nearly used.")
        }

        Item {
            Kirigami.FormData.isSection: true
        }

        Controls.ComboBox {
            objectName: "interval"
            readonly property var choices: [5, 10, 15, 30, 60]
            Kirigami.FormData.label: i18n("Read the limits every:")
            model: choices.map(minutes => page.minutesText(minutes))
            currentIndex: choices.indexOf(page.cfg_limitMinutes)
            displayText: page.minutesText(page.cfg_limitMinutes)  // also when it is not in the list
            onActivated: index => page.cfg_limitMinutes = choices[index]
        }
        Hint {
            text: i18n("They are also read when you open the drop-down. Claude Code can be rate limited when it asks too often, so choose a longer time if readings fail.")
        }

        Item {
            Kirigami.FormData.isSection: true
        }

        RowLayout {
            Kirigami.FormData.label: i18n("T3 Code history:")
            spacing: Kirigami.Units.smallSpacing

            Controls.Button {
                id: importButton
                objectName: "import"
                text: i18n("Import")
                icon.name: "document-import"
                enabled: !page.importing && !pause.running && page.cfg_sampleState === ""
                onClicked: page.backend.importT3("")
            }
            Controls.Button {
                text: i18n("Choose File…")
                icon.name: "document-open"
                enabled: importButton.enabled
                onClicked: chooser.open()
            }
        }
        // Right below the buttons, so that it is also in view in a small window
        RowLayout {
            objectName: "importing"
            visible: page.importing
            spacing: Kirigami.Units.smallSpacing

            Controls.BusyIndicator {
                implicitWidth: Kirigami.Units.iconSizes.small
                implicitHeight: Kirigami.Units.iconSizes.small
            }
            Controls.Label {
                text: i18n("Importing… You can close this window.")
            }
        }
        Kirigami.InlineMessage {
            id: message
            objectName: "outcome"
            Layout.fillWidth: true
            Layout.preferredWidth: Kirigami.Units.gridUnit * 20
            Layout.maximumWidth: Kirigami.Units.gridUnit * 24
            type: page.importOutcome ? page.importOutcome.type : Kirigami.MessageType.Information
            text: page.importOutcome ? page.importOutcome.text : ""
            showCloseButton: true

            // Its close button sets `visible`, so a binding would be lost after the first use.
            Connections {
                target: page
                function onImportOutcomeChanged() {
                    message.visible = page.importOutcome !== null;
                }
            }
        }
        Hint {
            text: i18n("Adds the Claude usage that T3 Code saved on this computer to your history. T3 Code's files stay as they are, and days that are in both count once.")
        }
    }

    FileDialog {
        id: chooser
        title: i18n("Choose T3 Code's Usage File")
        nameFilters: [i18n("T3 Code usage") + " (usage-scan-cache-v*.json)", i18n("All files") + " (*)"]
        // A hidden folder, so the dialog would not show the way to it.
        currentFolder: StandardPaths.writableLocation(StandardPaths.HomeLocation) + "/.t3/userdata"
        onAccepted: page.backend.importT3(page.pathOf(selectedFile))
    }
}
