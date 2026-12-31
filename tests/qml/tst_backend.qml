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
        compare(backend.failure, null);
        compare(backend.history, null);
        backend.loadHistory();
        tryVerify(() => backend.history !== null, 10000);
        verify(backend.history.days.length > 365);
    }

    function test_changes_state() {
        const backend = make("near");
        backend.sampleState = "reached";
        tryVerify(() => backend.reply && backend.reply.sample === "reached", 10000);
    }

    function test_quotes_words_for_the_shell() {
        const backend = make("normal");
        compare(backend.quote("it's $HOME"), "'it'\\''s $HOME'");
    }

    function test_failures() {
        const backend = make("normal");
        const before = backend.reply;
        const text = change => JSON.stringify(Object.assign({}, before, change));

        backend.finish("scan", 127, "");
        compare(backend.failure.code, "python_missing");
        backend.finish("scan", 0, "not json");
        compare(backend.failure.code, "internal");
        backend.finish("scan", 0, text({contract: 2}));
        compare(backend.failure.code, "contract");
        compare(backend.problems[0].code, "contract");
        compare(backend.reply, before);  // the last good answer stays

        backend.finish("scan", 0, text({generated_at: before.generated_at - 1, today: "old"}));
        compare(backend.failure, null);
        compare(backend.reply.today, before.today);  // an older answer does not win
    }

    function test_problems_of_a_scan_outlive_the_next_command() {
        const backend = make("normal");
        const text = problems => JSON.stringify(Object.assign({}, backend.reply, {problems: problems}));
        backend.finish("scan", 0, text([{source: "tokens", code: "log_unreadable", message: ""}]));
        backend.finish("limits", 0, text([{source: "limits", code: "claude_timeout", message: ""}]));
        compare(backend.problems.map(p => p.code), ["claude_timeout", "log_unreadable"]);
        backend.finish("scan", 0, text([]));
        compare(backend.problems.length, 0);
    }
}
