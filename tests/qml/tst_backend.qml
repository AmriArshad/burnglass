// Runs the real Python script through Plasma's executable engine.
import QtQuick
import QtTest
import "../../package/contents/ui/shared"

TestCase {
    id: test
    name: "Backend"

    // Plasma gives i18n() to widgets only.
    function i18n(text) {
        return text;
    }

    Component {
        id: maker
        Backend {}
    }

    function make(sampleState) {
        const backend = createTemporaryObject(maker, test, {sampleState: sampleState});
        tryVerify(() => backend.running.length === 0 && backend.reply !== null, 10000);
        return backend;
    }

    function test_reads_the_script() {
        const backend = make("near");
        compare(backend.reply.sample, "near");
        compare(backend.reply.limits.meters[0].percent, 91);
        compare(backend.now, backend.reply.generated_at);
        compare(backend.problems, []);
        verify(!backend.historyLoaded);
        backend.loadHistory();
        tryVerify(() => backend.history !== null, 10000);
        verify(backend.history.days.length > 365);
    }

    function test_changes_state() {
        const backend = make("near");
        backend.sampleState = "reached";
        tryVerify(() => backend.reply && backend.reply.sample === "reached", 10000);
        backend.finish("scan", 0, answer({sample: "near"}));  // asked before the change
        compare(backend.reply.sample, "reached");
    }

    function test_quotes_words_for_the_shell() {
        const backend = make("normal");
        compare(backend.quote("it's $HOME"), "'it'\\''s $HOME'");
    }

    // Notes what would run, and answers only when the test says so.
    Component {
        id: standIn
        Backend {
            property var log: []
            function execute(command, words) {
                log.push(words.slice(2).filter(w => !["--interval", "300"].includes(w)).join(" "));
            }
        }
    }

    function makeStandIn() {
        const backend = createTemporaryObject(standIn, test);
        for (const command of backend.running) {
            backend.finish(command, 0, answer());
        }
        compare(backend.running, []);
        backend.log = [];
        return backend;
    }

    function answer(change) {
        return JSON.stringify(Object.assign({contract: 1, sample: null, generated_at: 1000,
            limits: {meters: []}, problems: [], command_problems: []}, change));
    }

    function problem(source, code) {
        return {source: source, code: code, message: ""};
    }

    function codes(backend) {
        return backend.problems.map(p => p.code);
    }

    function test_failures() {
        const backend = makeStandIn();
        const before = backend.reply;
        backend.finish("scan", 127, "");
        compare(codes(backend), ["python_missing"]);
        backend.finish("scan", 0, "not json");
        compare(codes(backend), ["internal"]);
        backend.finish("scan", 0, answer({contract: 2}));
        compare(codes(backend), ["contract"]);
        backend.finish("scan", 1, answer({problems: [problem("backend", "python_old")]}));
        compare(codes(backend), ["python_old"]);
        compare(backend.reply, before);  // the last good answer stays

        backend.finish("limits", 0, answer());
        compare(codes(backend), ["python_old"]);  // another command does not hide it
        backend.finish("scan", 0, answer());
        compare(codes(backend), []);
    }

    function test_a_failed_snapshot_is_forgotten() {
        const backend = makeStandIn();
        backend.finish("snapshot", 0, "");
        compare(codes(backend), ["internal"]);
        backend.finish("scan", 0, answer());
        compare(codes(backend), []);
    }

    function test_the_clock_can_be_set_back() {
        const backend = makeStandIn();
        backend.finish("scan", 0, answer({generated_at: 1, today: "new"}));
        compare(backend.reply.today, "new");

        backend.runDue(100000);
        backend.running = [];
        backend.log = [];
        backend.runDue(90000);
        compare(backend.log, ["scan", "limits"]);
    }

    function test_what_is_due() {
        const backend = makeStandIn();
        const at = seconds => {
            backend.log = [];
            backend.runDue(seconds);
            backend.running = [];
            return backend.log.join();
        };
        at(100000);
        compare(at(100020), "");
        compare(at(100119), "");
        compare(at(100120), "scan");
        compare(at(100239), "");
        compare(at(100300), "scan,limits");
    }

    function test_limits_are_due_when_the_script_says_so() {
        const backend = makeStandIn();
        const at = seconds => {
            backend.log = [];
            backend.runDue(seconds);
            backend.running = [];
            return backend.log.includes("limits");
        };
        const next = seconds => backend.finish("limits", 0,
            answer({limits: {meters: [], next_try_at: seconds}}));
        verify(at(100000));
        next(100310);
        verify(!at(100309));  // the interval is over, the script's wait is not
        verify(at(100310));
        verify(!at(100330));  // asked just now
        next(103000);
        verify(!at(102999));  // back-off
        next(203000);
        verify(at(103000));  // a day ahead: from a wrong clock, so the interval counts
    }

    function test_a_crashing_reader_is_not_asked_every_minute_data() {
        const limits = {meters: [], next_try_at: 100000};  // stays in the past
        const crash = [problem("limits", "internal")];
        return [
            {tag: "in limits.py", code: 0, text: answer({limits: limits, command_problems: crash})},
            {tag: "the script", code: 1, text: answer({problems: crash})}
        ];
    }

    function test_a_crashing_reader_is_not_asked_every_minute(data) {
        const backend = makeStandIn();
        backend.finish("snapshot", 0, answer({limits: {meters: [], next_try_at: 100000}}));
        const asked = action => {
            backend.running = [];
            backend.log = [];
            action();
            return backend.log.filter(x => x.startsWith("limits")).join();
        };
        compare(asked(() => backend.runDue(100000)), "limits");
        backend.finish("limits", data.code, data.text);
        compare(asked(() => backend.opened()), "");
        compare(asked(() => backend.checkLimitsNow()), "limits --force");
        backend.finish("limits", data.code, data.text);
        compare(asked(() => backend.runDue(100060)), "");
        compare(asked(() => backend.runDue(100299)), "");
        compare(asked(() => backend.opened()), "limits --opened");  // over a minute later
        backend.finish("limits", data.code, data.text);
        compare(asked(() => backend.runDue(100598)), "");
        compare(asked(() => backend.runDue(100599)), "limits");
        backend.finish("limits", 0, answer());
        compare(asked(() => backend.opened()), "limits --opened");  // works again
    }

    function test_a_new_interval_asks_again() {
        const backend = makeStandIn();
        backend.intervalSeconds = 600;
        verify(backend.log[0].startsWith("limits"));
    }

    function test_an_overtaken_answer_is_checked_again() {
        const backend = makeStandIn();
        backend.run("limits");
        backend.run("history");
        backend.finish("limits", 0, answer({setup: "ready"}));
        backend.finish("history", 0, answer({setup: "signed_out", history: null}));
        compare(backend.log, ["limits", "history", "snapshot"]);
        backend.finish("snapshot", 0, answer({setup: "ready"}));
        compare(backend.reply.setup, "ready");
        compare(backend.log.length, 3);
    }

    function test_options() {
        const backend = makeStandIn();
        backend.opened();
        compare(backend.log, ["scan", "limits --opened", "history"]);
        backend.running = [];
        backend.log = [];
        backend.checkLimitsNow();
        backend.importT3("/some/file");
        compare(backend.log, ["limits --force", "import-t3 --path /some/file"]);
    }

    function test_a_check_waits_for_the_running_one() {
        const backend = makeStandIn();
        backend.run("limits");
        backend.checkLimitsNow();
        compare(backend.log, ["limits"]);
        backend.finish("limits", 0, answer());
        compare(backend.log, ["limits", "limits --force"]);
        backend.finish("limits", 0, answer());
        compare(backend.log.length, 2);  // once
    }

    function test_no_reading_starts_beside_a_login() {
        const backend = makeStandIn();
        const readings = () => backend.log.filter(x => x.startsWith("limits"));
        backend.signIn();
        backend.runDue(backend.clock + 10000);
        backend.opened();
        backend.checkLimitsNow();
        backend.intervalSeconds = 600;
        compare(readings(), []);
        verify(backend.log.includes("scan"));  // the logs have nothing to do with it
        backend.finish("sign-in", 0, answer({sign_in: {result: "done", command: ""}}));
        compare(readings().length, 1);
        verify(readings()[0].endsWith("--force"));
    }

    function test_a_reading_that_waits_does_not_start_beside_a_login() {
        const backend = makeStandIn();
        backend.run("limits");
        backend.checkLimitsNow();
        backend.signIn();
        backend.finish("limits", 0, answer());
        const started = () => backend.log.filter(x => x !== "snapshot");
        compare(started(), ["limits", "sign-in"]);
        backend.finish("sign-in", 0, answer({sign_in: {result: "failed", command: ""}}));
        compare(started(), ["limits", "sign-in", "limits --force"]);
    }

    function test_history_runs_again_after_a_scan() {
        const backend = makeStandIn();
        backend.opened();
        backend.finish("scan", 0, answer());
        compare(backend.log.filter(x => x === "history").length, 1);
        backend.finish("history", 0, answer({history: null}));
        compare(backend.log.filter(x => x === "history").length, 2);
        verify(backend.historyLoaded);
        backend.finish("history", 0, answer({history: {days: []}}));
        compare(backend.log.filter(x => x === "history").length, 2);
        compare(backend.history.days.length, 0);
    }

    function test_problems() {
        const backend = makeStandIn();
        backend.finish("snapshot", 0, answer({problems: [problem("archive", "archive_unreadable")]}));
        backend.finish("scan", 0, answer({command_problems: [problem("tokens", "log_unreadable")]}));
        compare(codes(backend), ["log_unreadable"]);  // the archive works again
        backend.finish("limits", 0, answer({problems: [problem("limits", "claude_timeout")]}));
        compare(codes(backend), ["claude_timeout", "log_unreadable"]);
        backend.finish("scan", 0, answer());
        compare(codes(backend), []);
    }
}
