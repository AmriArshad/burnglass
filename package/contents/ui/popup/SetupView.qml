pragma ComponentBehavior: Bound
// The way from a new install to the first reading: says what is missing, and offers one next step.
// Claude Code does the sign-in by itself, in the user's terminal. Burnglass only opens it.
import QtQuick
import QtQuick.Layouts
import "../shared"

Item {
    id: setup

    required property Backend backend
    // Replaced in the tests
    property var openPage: url => Qt.openUrlExternally(url)

    readonly property string installPage: "https://code.claude.com/docs/en/setup#install-claude-code"
    readonly property string updatePage: "https://code.claude.com/docs/en/setup#update-claude-code"

    readonly property var reply: backend.reply
    readonly property bool reading: backend.running.includes("limits")
    readonly property string signIn: backend.signInResult ? backend.signInResult.result : ""
    // Why the last try gave no limits. There is one reason at most.
    readonly property var problem: backend.problems.find(p => p.source === "limits") || null
    readonly property string reason: problem ? problem.code : ""

    // Where the user is on the way, or "" when there is nothing to say.
    readonly property string phase: {
        if (!reply) {
            return "";
        }
        if (backend.running.includes("sign-in") && reply.setup === "signed_out") {
            return "signing_in";
        }
        if (signIn === "done" && reading && !welcomed) {
            return "checking";
        }
        if (reply.setup === "claude_missing") {
            return "missing";
        }
        if (reason === "claude_old") {
            return "old";
        }
        if (reply.setup === "signed_out") {
            // The reading after the sign-in failed for another reason, so nothing says "signed out".
            return signIn === "done" && reason !== "signed_out" ? "unread"
                : signIn === "no_terminal" || "sign-in" in backend.failures ? "no_terminal" : "signed_out";
        }
        if (reply.limits.status === "no_plan") {
            return reply.setup === "first_run" || signIn === "done" ? "no_plan" : "";
        }
        if (reply.setup !== "first_run") {
            // Without limits, the limits part says why.
            return signIn === "done" && reply.limits.status === "ok" ? "welcome" : "";
        }
        return reading || reply.limits.status === "none" && !("limits" in backend.failures) ? "first_reading" : "unread";
    }
    // For the drop-down: whether there is anything to show, also beside a reading
    readonly property bool needed: phase !== ""
    // For the drop-down: this part also says what is wrong with the limits, and has the button for it
    readonly property bool explains: needed && phase !== "welcome"

    // Claude Code was asked again, and it gave an answer that changed nothing.
    readonly property bool still: checkedAgain && !backend.limitsCrashed()
    // {title, text, button, action}
    readonly property var words: ({
        "": { title: "", text: "" },
        missing: {
            title: i18n("Claude Code not found"),
            text: still ? i18n("It is still not there. If the installer has just ended, try once more.")
                : i18n("Burnglass reads your limits through Claude Code. Install it first, then come back here."),
            button: i18n("How to install it"),
            action: () => openPage(installPage)
        },
        old: {
            title: i18n("Claude Code is too old"),
            text: still ? i18n("This is still the old version. Burnglass needs 2.1.273 or newer.")
                : i18n("It does not report limits yet. Update it to version 2.1.273 or newer."),
            button: i18n("How to update it"),
            action: () => openPage(updatePage)
        },
        signed_out: {
            title: i18n("Not signed in"),
            text: reason !== "signed_out" && problem ? problem.message + " " + i18n("Its last answer was that nobody is signed in.")
                : signIn === "failed" ? i18n("The sign-in did not finish. You can try again.")
                : signIn === "done" && !backend.limitsCrashed() ? i18n("The sign-in ended, but Claude Code still says that nobody is signed in.")
                : still ? i18n("Claude Code still says that nobody is signed in.")
                : reply && reply.sign_in_open ? i18n("A sign-in window is still open. Finish there, or open a new one.")
                : i18n("Sign in once. A terminal opens, and your browser does the rest."),
            button: i18n("Sign in"),
            action: () => backend.signIn()
        },
        signing_in: {
            title: i18n("Finish in the terminal"),
            text: still && reason === "signed_out" ? i18n("Claude Code still says that nobody is signed in. Burnglass notices when you are done there.")
                : i18n("Claude Code is signing you in there and in your browser. Burnglass notices when it is done.")
        },
        no_terminal: {
            title: signIn === "no_terminal" ? i18n("No terminal opened") : i18n("The sign-in did not start"),
            text: still && reason === "signed_out" ? i18n("Claude Code still says that nobody is signed in. Run this command in a terminal, or try again.")
                : i18n("Open a terminal yourself and run this command, then check again. Or try once more."),
            button: i18n("Sign in"),
            action: () => backend.signIn()
        },
        checking: {
            title: i18n("Signed in"),
            text: i18n("Reading your limits. This takes a few seconds.")
        },
        welcome: {
            title: i18n("Signed in"),
            text: i18n("That was all. From now on Burnglass reads your limits by itself.")
        },
        first_reading: {
            title: i18n("Reading your limits…"),
            text: backend.running.includes("scan")
                ? i18n("This takes a few seconds. Long Claude Code logs can take a minute the first time.")
                : i18n("This takes a few seconds.")
        },
        unread: {
            title: i18n("No reading yet"),
            text: (signIn === "done" ? i18n("The sign-in worked.") + " " : "")
                + (problem ? problem.message + " " : "") + i18n("Burnglass keeps trying by itself."),
            button: i18n("Try again"),
            action: () => check()
        },
        no_plan: {
            title: i18n("No plan limits"),
            text: i18n("This sign-in has no limits to show, for example because it uses an API key. Your tokens are still counted.")
        }
    })[phase]

    readonly property bool canCheck: ["missing", "old", "signed_out", "signing_in", "no_terminal"].includes(phase)
    // The command to type when no terminal opened
    readonly property string command: phase !== "no_terminal" ? ""
        : backend.signInResult && backend.signInResult.command || "claude auth login"

    // With an old reading the limits below have the only hourglass.
    readonly property bool alone: reply !== null && reply.limits.meters.length === 0
    readonly property int step: ({ missing: 0, old: 0, signed_out: 1, signing_in: 1, no_terminal: 1 })[phase] ?? 2

    // Before the first answer nobody knows whether Claude Code is there and signed in.
    readonly property bool stepKnown: step < 2 || signIn === "done" || reply !== null && reply.claude.signed_in === true

    // The user asked, and the answer was the same as before: say so, or the button seems dead.
    property bool checking: false
    property bool checkedAgain: false
    property bool welcomed: false  // the sign-in led to a first reading

    // The height of the text before a check, so that the buttons stay under the pointer
    property real textHeight: 0

    function check() {
        checking = true;
        textHeight = body.height;
        backend.checkLimitsNow();
    }

    onReadingChanged: {
        if (!reading && checking) {
            checking = false;
            checkedAgain = true;
        }
    }
    onPhaseChanged: {
        copied.stop();
        textHeight = 0;
        checkedAgain = false;
        // Not here, because the phase itself depends on what they change
        if (phase === "welcome") {
            Qt.callLater(() => welcomed = signIn === "done");
        } else if (welcomed) {
            // Signed out again later. The old sign-in has nothing to do with that.
            Qt.callLater(setup.forget);
        }
    }
    function forget() {
        backend.signInResult = null;
        checkedAgain = false;
        welcomed = false;
    }
    // What a sign-in led to is news once. The command to type stays.
    Connections {
        target: setup.Window.window
        function onVisibleChanged() {
            if (!setup.Window.window.visible && !setup.reading && setup.signIn !== "no_terminal") {
                setup.forget();
            }
        }
    }

    implicitHeight: Math.max(glass.visible ? glass.height : 0, column.implicitHeight)

    Accessible.role: Accessible.Grouping
    Accessible.name: i18n("Setup")

    Hourglass {
        id: glass
        visible: setup.alone
        block: Math.round(Mocha.textSize * 0.6)
        known: false
        frameColor: Mocha.unknown
        usedColor: Mocha.oldFill
        leftColor: Mocha.surface2
    }

    ColumnLayout {
        id: column
        x: glass.visible ? glass.width + 2 * Mocha.gap : 0
        width: setup.width - x
        y: Math.round((setup.height - height) / 2)
        spacing: Mocha.gap

        ColumnLayout {
            Layout.fillWidth: true
            spacing: 0

            Text {
                objectName: "title"
                Layout.fillWidth: true
                text: setup.words.title
                textFormat: Text.PlainText
                color: Mocha.text
                font.pixelSize: Mocha.titleSize
                font.bold: true
                wrapMode: Text.WordWrap
                Accessible.role: Accessible.Heading
            }
            Text {
                id: body
                objectName: "text"
                Layout.fillWidth: true
                Layout.minimumHeight: setup.textHeight
                text: setup.words.text
                textFormat: Text.PlainText
                color: Mocha.subtext0
                font.pixelSize: Mocha.textSize
                wrapMode: Text.WordWrap
            }
        }

        RowLayout {
            visible: setup.command !== ""
            spacing: Mocha.gap

            TextEdit {
                id: commandText
                objectName: "command"
                Layout.fillWidth: true
                text: setup.command
                textFormat: TextEdit.PlainText
                readOnly: true
                selectByMouse: true
                activeFocusOnTab: true
                color: Mocha.text
                selectionColor: Mocha.accent
                selectedTextColor: Mocha.base
                font.family: "monospace"
                font.pixelSize: Mocha.textSize
                wrapMode: TextEdit.WrapAnywhere
                Accessible.name: text
            }
            TextButton {
                objectName: "copy"
                Layout.rightMargin: -padding  // the word ends where the lines end
                text: copied.running ? i18n("Copied") : i18n("Copy")
                onClicked: {
                    commandText.selectAll();
                    commandText.copy();
                    commandText.deselect();
                    copied.restart();
                }
            }
        }

        RowLayout {
            visible: setup.words.button !== undefined || setup.canCheck
            spacing: Mocha.gap

            SetupButton {
                objectName: "main"
                visible: setup.words.button !== undefined
                text: busy ? i18n("Checking…") : setup.words.button || ""
                busy: setup.reading && !setup.canCheck
                onClicked: {
                    if (!busy) {
                        setup.words.action();
                    }
                }
            }
            TextButton {
                objectName: "again"
                Layout.leftMargin: setup.words.button === undefined ? -padding : 0  // alone: in line with the text
                visible: setup.canCheck
                busy: setup.reading
                text: busy ? i18n("Checking…") : i18n("Check again")
                onClicked: {
                    if (!busy) {
                        setup.check();
                    }
                }
            }
        }

        // The three steps. Full is done, a frame is now, dim comes later.
        RowLayout {
            objectName: "steps"
            visible: setup.alone && setup.stepKnown && setup.phase !== "no_plan"
            spacing: 2 * Mocha.gap
            Accessible.role: Accessible.StaticText
            Accessible.name: i18n("Step %1 of 3", setup.step + 1)

            Repeater {
                model: [i18n("Claude Code"), i18n("Sign-in"), i18n("First reading")]

                Row {
                    id: mark
                    required property string modelData
                    required property int index
                    readonly property bool done: index < setup.step
                    readonly property bool now: index === setup.step
                    spacing: Mocha.gap / 2

                    Rectangle {
                        objectName: "block" + mark.index
                        anchors.verticalCenter: parent.verticalCenter
                        width: 8
                        height: 8
                        color: mark.done ? Mocha.accent : mark.now ? "transparent" : Mocha.surface0
                        border.width: mark.now ? 2 : 0
                        border.color: Mocha.accent
                    }
                    Text {
                        text: mark.modelData
                        color: mark.now ? Mocha.text : Mocha.subtext0
                        font.pixelSize: Mocha.smallSize
                        font.bold: mark.now
                        Accessible.ignored: true
                    }
                }
            }
        }
    }

    Timer {
        id: copied
        interval: 3000
    }
}
