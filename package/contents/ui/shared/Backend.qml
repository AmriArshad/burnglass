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
    // The `history` part. Null until loadHistory() has answered, and also when the history is
    // not known; historyLoaded tells the two apart.
    property var history: null
    property bool historyLoaded: false
    // The `import` part of the last import, or null.
    property var importResult: null
    // Everything that is wrong now: [{source, code, message}]
    readonly property var problems: joinProblems(reply, commandProblems, failures)
    // By command: set when the script itself could not run, crashed or gave no JSON.
    property var failures: ({})
    // Names of the commands that are running now.
    property var running: []

    // Unix seconds. Sample data has its own fixed time, so that its ages stay true.
    readonly property int now: reply && reply.sample ? reply.generated_at : clock

    property int clock: Math.floor(Date.now() / 1000)
    property var commandProblems: ({})
    property var lastRun: ({})
    property var waiting: ({})
    property bool historyWanted: false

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
        historyWanted = true;
        request("history");
    }

    // Right after a sign-in, or when the user asks: does not wait for back-off.
    function checkLimitsNow() {
        request("limits", ["--force"]);
    }

    // Without a path the script looks in the usual place.
    function importT3(path) {
        run("import-t3", path ? ["--path", path] : []);
    }

    // As run(), but a command that is running now runs once more afterwards.
    function request(command, options) {
        if (running.includes(command)) {
            waiting[command] = options || [];
        } else {
            run(command, options);
        }
    }

    function run(command, options) {
        if (running.includes(command)) {
            return;
        }
        running = running.concat(command);
        lastRun[command] = clock;
        backend.execute(command, ["python3", script, command, "--interval", intervalSeconds.toString()]
            .concat(options || [])
            .concat(sampleState ? ["--sample", sampleState] : []));
    }

    function execute(command, words) {
        // The engine starts a source once, so the name must be new each time.
        executable.connectSource(words.map(quote).join(" ") + " # " + command + " " + Date.now());
    }

    function quote(word) {
        return "'" + word.replace(/'/g, "'\\''") + "'";
    }

    function finish(command, exitCode, text) {
        running = running.filter(name => name !== command);
        accept(command, exitCode, text);
        if (command in waiting) {
            const options = waiting[command];
            delete waiting[command];
            run(command, options);
        }
    }

    function accept(command, exitCode, text) {
        let parsed = null;
        try {
            parsed = JSON.parse(text);
        } catch (error) {
            fail(command, exitCode === 127
                ? {source: "backend", code: "python_missing", message: i18n("Python 3 was not found.")}
                : {
                    source: "backend",
                    code: "internal",
                    message: i18n("Burnglass could not run its own script (exit code %1).", exitCode)
                });
            return;
        }
        if (parsed.contract !== 1) {
            // After an update the running widget can meet a newer script.
            fail(command, {
                source: "backend",
                code: "contract",
                message: i18n("Burnglass was updated. Log out and in to finish.")
            });
            return;
        }
        if (exitCode !== 0) {
            fail(command, parsed.problems[0]);
            return;
        }
        if (parsed.sample !== (sampleState || null)) {
            return;  // asked before the sample state changed
        }
        // Every command prints all that a snapshot does, so any success makes up for that one.
        const left = Object.assign({}, failures);
        delete left[command];
        delete left.snapshot;
        failures = left;
        commandProblems = Object.assign({}, commandProblems, {[command]: parsed.command_problems});
        // Commands work out what they print at their end, so the last to arrive is the newest.
        // Do not compare times here: the clock can be set back.
        reply = parsed;
        if (command === "history") {
            history = parsed.history;
            historyLoaded = true;
        }
        if (command === "import-t3") {
            importResult = parsed.import;
        }
        if (historyWanted && (command === "scan" || command === "import-t3")) {
            loadHistory();
        }
    }

    function fail(command, problem) {
        failures = Object.assign({}, failures, {[command]: problem});
    }

    // reply.problems is about what is saved, and each reply has all of it. The others are about
    // the work of one command, and stay until that command runs again.
    function joinProblems(reply, byCommand, failures) {
        const all = Object.values(failures)
            .concat(reply ? reply.problems : [])
            .concat(...Object.values(byCommand));
        return all.filter((p, i) => all.findIndex(q => q.source === p.source && q.code === p.code) === i);
    }

    function runDue(now) {
        clock = now;
        const due = (command, seconds) => {
            const passed = now - lastRun[command];
            // Never ran, long enough ago, or the clock was set back.
            return !(command in lastRun) || passed >= seconds || passed < 0;
        };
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
        historyLoaded = false;
        request("snapshot");
        if (historyWanted) {
            loadHistory();
        }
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
        onTriggered: backend.runDue(Math.floor(Date.now() / 1000))
    }
}
