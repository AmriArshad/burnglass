// Runs the Python script and holds what it printed. Views read `reply` and `history`.
import QtQuick
import org.kde.plasma.plasma5support as Plasma5Support

Item {
    id: backend

    // Set by main.qml
    property int intervalSeconds: 300
    property string sampleState: ""

    // The newest reply of any command, or null before the first one. See docs/data.md.
    property var reply: null
    // The `history` part, or null until loadHistory() has answered.
    property var history: null
    // The `import` part of the last import, or null.
    property var importResult: null
    // Everything that is wrong now: [{source, code, message}]
    readonly property var problems: joinProblems(reply, commandProblems, failure)
    // Set when the script itself could not run or gave no JSON.
    property var failure: null
    // Names of the commands that are running now.
    property var running: []

    // Unix seconds. Sample data has its own fixed time, so that its ages stay true.
    readonly property int now: reply && reply.sample ? reply.generated_at : clock

    property int clock: Math.floor(Date.now() / 1000)
    property var commandProblems: ({})
    property var lastRun: ({})

    readonly property int scanSeconds: 120
    readonly property string script: decodeURIComponent(
        Qt.resolvedUrl("../../code/main.py").toString().replace(/^file:\/\//, ""))

    // For the drop-down, each time it opens.
    function opened() {
        run("scan");
        run("limits", ["--opened"]);
        loadHistory();
    }

    function loadHistory() {
        run("history");
    }

    function readLimits() {
        run("limits", ["--opened"]);
    }

    // Without a path the script looks in the usual place.
    function importT3(path) {
        run("import-t3", path ? ["--path", path] : []);
    }

    function run(command, options) {
        if (running.includes(command)) {
            return;
        }
        const words = ["python3", script, command, "--interval", intervalSeconds.toString()]
            .concat(options || [])
            .concat(sampleState ? ["--sample", sampleState] : []);
        running = running.concat(command);
        lastRun[command] = Date.now() / 1000;
        // The engine starts a source once, so the name must be new each time.
        const source = words.map(quote).join(" ") + " # " + command + " " + Date.now();
        executable.connectSource(source);
    }

    function quote(word) {
        return "'" + word.replace(/'/g, "'\\''") + "'";
    }

    function finish(command, exitCode, text) {
        running = running.filter(name => name !== command);
        let parsed = null;
        try {
            parsed = JSON.parse(text);
        } catch (error) {
            const code = exitCode === 127 ? "python_missing" : "internal";
            failure = {
                source: "backend",
                code: code,
                message: code === "python_missing" ? i18n("Python 3 was not found.")
                    : i18n("Burnglass could not run its own script (exit code %1).", exitCode)
            };
            return;
        }
        if (parsed.contract !== 1) {
            // After an update the running widget can meet a newer script.
            failure = {
                source: "backend",
                code: "contract",
                message: i18n("Burnglass was updated. Log out and in to finish.")
            };
            return;
        }
        if (exitCode !== 0) {
            failure = parsed.problems[0];
            return;
        }
        failure = null;
        commandProblems = Object.assign({}, commandProblems, {
            [command]: parsed.problems.filter(p => p.source !== "limits")
        });
        // Two commands can overlap: the older answer must not win.
        if (!reply || parsed.sample !== reply.sample || parsed.generated_at >= reply.generated_at) {
            reply = parsed;
        }
        if (parsed.history) {
            history = parsed.history;
        }
        if (command === "import-t3") {
            importResult = parsed.import;
        }
        if (history && (command === "scan" || command === "import-t3")) {
            loadHistory();
        }
    }

    // The limits' problems are saved by the script; the others belong to one command.
    function joinProblems(reply, byCommand, failure) {
        const all = (failure ? [failure] : [])
            .concat(reply ? reply.problems.filter(p => p.source === "limits") : []);
        for (const command in byCommand) {
            all.push(...byCommand[command]);
        }
        return all.filter((p, i) => all.findIndex(q => q.source === p.source && q.code === p.code) === i);
    }

    function runDue() {
        clock = Math.floor(Date.now() / 1000);
        const due = (command, seconds) => clock - (lastRun[command] || 0) >= seconds;
        if (due("scan", scanSeconds)) {
            run("scan");
        }
        if (due("limits", intervalSeconds)) {
            run("limits");
        }
    }

    onSampleStateChanged: {
        reply = null;
        history = null;
        run("snapshot");
    }

    Component.onCompleted: run("snapshot")

    Plasma5Support.DataSource {
        id: executable
        engine: "executable"
        onNewData: (source, data) => {
            disconnectSource(source);
            const command = source.slice(source.lastIndexOf("#") + 2).split(" ")[0];
            backend.finish(command, data["exit code"], data["stdout"]);
        }
    }

    // One clock for ages and for what is due. It also catches up after sleep.
    Timer {
        interval: 20000
        running: true
        repeat: true
        triggeredOnStart: true
        onTriggered: backend.runDue()
    }
}
