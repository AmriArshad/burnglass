// The panel's words, sizes and drawings. Colours and looks are checked by eye, on screenshots.
import QtQuick
import QtQuick.Layouts
import QtTest
import org.kde.kirigami as Kirigami
import "../../package/contents/ui/shared"
import "../../package/contents/ui/panel"

TestCase {
    id: test
    name: "Panel"
    when: windowShown
    visible: true  // or no part of the panel counts as visible
    width: 1200
    height: 600

    // Plasma gives these to widgets only.
    function i18n(text, ...values) {
        return values.reduce((all, value, i) => all.replace("%" + (i + 1), value), text);
    }
    function i18nc(context, text, ...values) {
        return i18n(text, ...values);
    }

    readonly property int noon: new Date(2027, 0, 14, 12).getTime() / 1000

    // A backend that runs nothing: the tests set what it holds.
    component Fake: Backend {
        clock: test.noon
        function run() {}
        function runDue() {}
    }
    // One object, so that its parts also end together.
    Component {
        id: sceneMaker
        Item {
            readonly property alias backend: fake
            readonly property alias summary: words
            Fake {
                id: fake
            }
            PanelSummary {
                id: words
                backend: fake
            }
        }
    }
    Component {
        id: viewMaker
        PanelView {}
    }
    Component {
        id: meterMaker
        SegmentMeter {
            width: 109
            height: 8
            gap: 1
        }
    }
    Component {
        id: glassMaker
        Hourglass {
            block: 10
        }
    }
    Component {
        id: figureMaker
        Figure {}
    }
    SignalSpy {
        id: spy
        signalName: "toggled"
    }

    function limitOf(kind, percent, level, more) {
        const label = { session: "5-hour limit", weekly_all: "Weekly limit" }[kind] || "Weekly limit, Opus";
        return Object.assign({ kind: kind, label: label, percent: percent, level: level || "normal",
            scope: kind === "weekly_scoped" ? "Opus" : null, resets_at: noon + 7980 }, more);
    }

    function make(meters, change) {
        const scene = createTemporaryObject(sceneMaker, test);
        const reply = {
            generated_at: noon, today: "2027-01-14", setup: "ready", sample: null, problems: [],
            limits: { status: "ok", read_at: noon - 120, stale_at: noon + 780, next_try_at: null, meters: meters },
            usage_today: { tokens: { total: 29912345 } }
        };
        if (change) {
            change(reply, scene.backend);
        }
        scene.backend.reply = reply;
        return scene.summary;
    }

    function normal(change) {
        return make([limitOf("session", 42), limitOf("weekly_all", 27), limitOf("weekly_scoped", 12)], change);
    }

    function show(summary, vertical, thickness, more) {
        const view = viewMaker.createObject(summary.backend.parent, Object.assign({ summary: summary, vertical: vertical }, more));
        verify(view);
        if (vertical) {
            view.width = thickness;
            view.height = Qt.binding(() => view.Layout.minimumHeight);
        } else {
            view.height = thickness;
            view.width = Qt.binding(() => view.Layout.minimumWidth);
        }
        waitForItemPolished(view);
        wait(20);  // the layout inside follows one frame later
        return view;
    }

    function all(item, test, found) {
        found = found || [];
        for (const child of item.children) {
            if (child.visible) {
                if (test(child)) {
                    found.push(child);
                }
                all(child, test, found);
            }
        }
        return found;
    }

    function texts(view) {
        return all(view, item => item instanceof Text && item.text !== "").map(item => item.text);
    }

    // --- What it says

    function test_normal() {
        const s = normal();
        compare(s.session.percent, 42);
        compare(s.week.percent, 27);
        compare(s.extra, null);
        compare(s.pressing, s.session);
        compare(s.message, null);
        verify(!s.stale);
        compare(s.tokensText, "29.9M");
        compare(s.tokensBrief, "30M");
        const lines = s.tooltip.split("\n");
        const time = new Date((noon + 7980) * 1000).toLocaleTimeString(Qt.locale(), Locale.ShortFormat);
        compare(lines[0], "5-hour limit: 42% used, resets in 2h 13m (" + time + ")");
        compare(lines[3], "Limits: read 2m ago");
        compare(lines[4], "Tokens today: " + Format.exact(29912345) + ", on this computer");
        compare(s.spoken, "Burnglass. 5-hour limit 42% used. Weekly limit 27% used. 29.9M tokens today");
    }

    function test_reset_on_another_day_has_its_weekday() {
        const at = noon + 3 * 86400;
        const s = make([limitOf("session", 41.6, "normal", { resets_at: at })]);
        const day = new Date(at * 1000).toLocaleDateString(Qt.locale(), "ddd");
        verify(s.tooltip.includes("41.6% used, resets in 3d (" + day + " "), s.tooltip);
    }

    function test_no_guess_after_a_reset() {
        const s = make([limitOf("session", 95, "near", { resets_at: noon - 1 }), limitOf("weekly_all", 27)]);
        compare(s.session.percent, null);
        compare(s.session.level, "normal");
        compare(s.pressing.percent, 27);
        verify(s.tooltip.startsWith("5-hour limit: has reset since the last reading"));
        verify(!s.tooltip.includes("95"));
        verify(s.spoken.includes("5-hour limit not known"));
    }

    function test_unknown_is_not_zero() {
        const zero = make([limitOf("session", 0), limitOf("weekly_all", 0)], r => r.usage_today.tokens.total = 0);
        compare(zero.session.percent, 0);
        compare(zero.tokensText, "0");
        compare(zero.pressing, zero.session);
        const unknown = make([], r => r.usage_today = null);
        compare(unknown.session.percent, null);
        compare(unknown.pressing, null);
        compare(unknown.tokensText, "–");
        verify(unknown.tooltip.includes("Tokens today: not known"));
    }

    function test_another_limit_joins_when_nearly_used() {
        const s = make([limitOf("session", 42), limitOf("weekly_all", 27), limitOf("weekly_scoped", 85, "near"),
            limitOf("weekly_scoped", 97, "near", { scope: "A very long model name" })]);
        compare(s.extra.percent, 97);
        compare(s.extra.label, "A very long…");
        compare(s.pressing, s.extra);
        verify(texts(show(s, false, 32)).includes("97%"));
        const over = make([limitOf("session", 42), limitOf("weekly_scoped", 97, "near", { resets_at: noon })]);
        compare(over.extra, null);
    }

    function test_stale() {
        const s = normal(r => {
            r.limits.read_at = noon - 3 * 3600 - 700;
            r.limits.stale_at = noon;
        });
        verify(s.stale);
        compare(s.oldAge, "3h");
        verify(s.tooltip.includes("Old reading: read 3h 12m ago"));
        verify(s.spoken.includes("Old reading"));
        verify(texts(show(s, false, 32)).includes("3h old"));
        verify(texts(show(s, true, 32)).includes("3h\nold"));
        const back = normal(r => {
            r.limits.read_at = noon + 9000;
            r.limits.stale_at = noon;
        });
        compare(back.oldAge, "");
        verify(texts(show(back, false, 32)).includes("old"));
    }

    function test_messages_data() {
        return [
            { tag: "first run", setup: "first_run", text: "First reading…", tokens: false },
            { tag: "missing", setup: "claude_missing", text: "Claude Code not found", tokens: false },
            { tag: "signed out", setup: "signed_out", text: "Not signed in", total: 5, tokens: true },
            { tag: "too old", setup: "ready", problem: "claude_old", text: "Claude Code too old", total: 5, tokens: true },
            { tag: "too old, first run", setup: "first_run", problem: "claude_old", text: "Claude Code too old", tokens: false },
            { tag: "too old, was signed out", setup: "signed_out", problem: "claude_old", text: "Claude Code too old", tokens: false },
            { tag: "missing, was too old", setup: "claude_missing", problem: "claude_old", text: "Claude Code not found", tokens: false },
            { tag: "no plan", setup: "ready", status: "no_plan", text: "No plan limits", tokens: true }
        ];
    }

    function test_messages(data) {
        const s = make([], r => {
            r.setup = data.setup;
            r.limits.status = data.status || "none";
            r.usage_today.tokens.total = data.total || 0;
            r.problems = data.problem ? [{ source: "limits", code: data.problem, message: "m" }] : [];
        });
        compare(s.message.text, data.text);
        compare(s.showTokens, data.tokens);
        const shown = texts(show(s, false, 32));
        verify(shown.includes(data.text));
        verify(!shown.includes("5h"));
        compare(shown.includes("today"), data.tokens);
    }

    // Both need the user, so their words stand in place of an older reading.
    function test_missing_or_old_claude_hides_an_older_reading() {
        for (const [code, setup, text, brief] of [["claude_missing", "claude_missing", "Claude Code not found", "Set up"],
                ["claude_old", "ready", "Claude Code too old", "Too old"]]) {
            const s = normal(r => {
                r.setup = setup;
                r.problems = [{ source: "limits", code: code, message: "Words about it." }];
            });
            for (const vertical of [false, true]) {
                const view = show(s, vertical, 32);
                compare(texts(view), [vertical ? brief : text, "today", vertical ? "30M" : "29.9M"]);
                verify(!glassOf(view).known);
            }
            verify(!s.showAge);
            verify(s.tooltip.includes("42% used"));
            verify(s.tooltip.includes("Words about it."));
        }
    }

    function test_crash_and_loading() {
        const scene = createTemporaryObject(sceneMaker, test);
        const backend = scene.backend;
        const s = scene.summary;
        compare(s.message, null);
        compare(s.tooltip, "Loading");
        compare(s.pressing, null);
        backend.fail("snapshot", { source: "backend", code: "internal", message: "It broke." });
        compare(s.message.text, "Not working");
        compare(s.tooltip, "It broke.");
    }

    function test_first_run_that_fails_says_so() {
        const s = make([], (r, backend) => {
            r.setup = "first_run";
            backend.fail("limits", { source: "backend", code: "internal", message: "It broke." });
        });
        compare(s.message.text, "No reading");
        verify(s.tooltip.includes("It broke."));
    }

    function test_old_tokens() {
        const s = normal();
        verify(!s.tokensOld);
        s.backend.fail("scan", { source: "backend", code: "internal", message: "It broke." });
        verify(s.tokensOld);
        verify(s.tooltip.includes("or more (not up to date)"));
        for (const [problem, old] of [[{ source: "archive", code: "archive_unreadable" }, true],
                [{ source: "tokens", code: "internal" }, true], [{ source: "tokens", code: "log_unreadable" }, true],
                [{ source: "tokens", code: "bad_date" }, false]]) {
            const one = normal((r, backend) => backend.commandProblems = { scan: [problem] });
            compare(one.tokensOld, old, problem.code);
            compare(one.tooltip.includes("or more (not up to date)"), old, problem.code);
            compare(tokensOf(show(one, false, 32)).old, old, problem.code);
        }
        const later = normal((r, backend) => backend.clock = noon + 601);
        verify(later.tokensOld);
        compare(later.tokensText, "29.9M");
        const tomorrow = normal((r, backend) => backend.clock = noon + 86400);
        compare(tomorrow.tokensText, "–");  // yesterday's count is not today's
    }

    function test_short_numbers() {
        const s = normal();
        const cases = [[0, "0"], [950, "950"], [9900, "9.9K"], [9960, "10K"], [31400000, "31M"],
            [999400000, "999M"], [1234000000, "1.2B"], [88812345678, "89B"]];
        for (const [count, text] of cases) {
            compare(s.brief(count), text);
        }
        compare(s.exactPercent(99.97), "99.9%");
        compare(s.exactPercent(100), "100%");
    }

    function test_tooltip_fits_eight_lines() {
        const many = [1, 2, 3, 4, 5, 6].map(i => limitOf("weekly_scoped", i));
        const s = make(many, r => r.problems = [1, 2, 3, 4].map(i => ({ source: "s" + i, code: "c", message: "m" })));
        compare(s.tooltip.split("\n").length, 8);
        verify(s.tooltip.includes("Tokens today"));
    }

    // --- What the cells show. The words above can be right while the drawing is wrong.

    // The visible limits: [label, number, percent of the bar or null, old, height of the blocks]
    function cells(view) {
        return all(view, item => item instanceof LimitCell).map(cell => {
            const words = texts(cell);
            const bar = all(cell, item => item instanceof SegmentMeter)[0];
            const drawn = all(bar, item => ["fill", "solid"].includes(item.objectName) && item.width > 0);
            compare(drawn.length > 0, bar.known && bar.percent > 0);
            return [words[0], words[1], bar.known ? bar.percent : null, bar.old,
                drawn.length ? drawn[0].height / bar.height : 0];
        });
    }

    function glassOf(view) {
        return all(view, item => item instanceof Hourglass)[0];
    }

    function tokensOf(view) {
        return all(view, item => item instanceof TokenCell)[0];
    }

    function colorOf(item, name) {
        return all(item, part => part.objectName === name)[0].color;
    }

    function test_cells_normal() {
        const view = show(make([limitOf("session", 42), limitOf("weekly_all", 67)]), false, 32);
        compare(cells(view), [["5h", "42%", 42, false, 1], ["week", "67%", 67, false, 1]]);
        const glass = glassOf(view);
        compare([glass.known, glass.percent], [true, 67]);  // the most pressing one
        verify(Qt.colorEqual(glass.usedColor, glass.Kirigami.Theme.positiveTextColor));
        compare(texts(tokensOf(view)), ["today", "29.9M"]);
        verify(!tokensOf(view).old);
    }

    // --- What the user wants to see (settings)

    // The visible parts from left to right: glass, the labels of the limits, age, line, tokens
    function parts(view) {
        const age = all(view, item => item.visible && (item.text || "").includes("old")).length > 0;
        const line = all(view, item => item instanceof Rectangle && item.parent.parent === view && item.width > 0);
        return [].concat(glassOf(view) ? "glass" : [], cells(view).map(cell => cell[0]), age ? "age" : [],
            line.length > 0 ? "line" : [], tokensOf(view) ? "tokens" : []).join(" ");
    }

    // want: letters for 5-hour limit, week, tokens, glass
    function choose(summary, want) {
        summary.wantSession = want.includes("5");
        summary.wantWeek = want.includes("w");
        summary.wantTokens = want.includes("t");
        summary.wantHourglass = want.includes("g");
        return summary;
    }

    function test_choice_data() {
        return [
            { tag: "all", want: "5wtg", parts: "glass 5h week line tokens", glass: 42, old: "glass 5h week age line tokens" },
            { tag: "no session", want: "wtg", parts: "glass week line tokens", glass: 27, old: "glass week age line tokens" },
            { tag: "no week, no glass", want: "5t", parts: "5h line tokens", old: "5h age line tokens" },
            { tag: "no tokens", want: "5wg", parts: "glass 5h week", glass: 42, old: "glass 5h week age" },
            { tag: "only the week", want: "w", parts: "week", old: "week age" },
            { tag: "only tokens", want: "t", parts: "tokens", old: "glass age line tokens" },
            { tag: "glass and tokens", want: "tg", parts: "glass line tokens", glass: 42, old: "glass age line tokens" },
            { tag: "only the glass", want: "g", parts: "glass", glass: 42, old: "glass age" },
            { tag: "nothing, by hand", want: "", parts: "glass", glass: 42, old: "glass age" }
        ];
    }

    function test_choice(data) {
        for (const vertical of [false, true]) {
            const view = show(choose(normal(), data.want), vertical, 48);
            compare(parts(view), data.parts);
            if (data.glass) {
                compare(glassOf(view).percent, data.glass);
            }
            const old = show(choose(normal(r => {
                r.limits.read_at = noon - 3 * 3600;
                r.limits.stale_at = noon;
            }), data.want), vertical, 48);
            compare(parts(old), data.old);
        }
    }

    function test_hidden_limits_join_when_nearly_used() {
        for (const [session, week, want, shown] of [["near", "normal", "t", "5h! line tokens"],
                ["normal", "reached", "t", "week! line tokens"], ["reached", "near", "g", "glass 5h! week!"],
                ["near", "normal", "wg", "glass 5h! week"]]) {
            const s = choose(make([limitOf("session", session === "normal" ? 20 : 90, session),
                limitOf("weekly_all", week === "normal" ? 30 : 100, week)]), want);
            compare(parts(show(s, false, 32)), shown);
            verify(s.spoken.includes(session === "normal" ? "Weekly limit 100% used" : "5-hour limit 90% used"));
        }
        const other = choose(make([limitOf("session", 20), limitOf("weekly_scoped", 90, "near")]), "t");
        compare(parts(show(other, false, 32)), "Opus! line tokens");
        const over = choose(make([limitOf("session", 90, "near", { resets_at: noon })]), "t");
        compare(parts(show(over, false, 32)), "tokens");
    }

    function test_hidden_parts_are_not_spoken() {
        const s = choose(normal(), "t");
        compare(s.spoken, "Burnglass. 29.9M tokens today");
        verify(s.tooltip.includes("5-hour limit: 42% used"));  // the tooltip keeps everything
        compare(choose(normal(), "w").spoken, "Burnglass. Weekly limit 27% used");
    }

    function test_hidden_limits_without_a_reading() {
        const failed = status => parts(show(choose(make([], r => r.limits.status = status), "t"), false, 32));
        compare(failed("failed"), "glass line tokens");
        compare(failed("ok"), "tokens");  // the server says that there are no limits
        compare(failed("none"), "tokens");  // not asked yet
        const signedOut = choose(normal(r => {
            r.setup = "signed_out";
            r.limits.stale_at = noon;
        }), "t");
        compare(parts(show(signedOut, false, 32)), "line tokens");  // the words are the sign
        verify(!signedOut.showAge);
        verify(!signedOut.spoken.includes("Old reading"));
    }

    function test_choice_and_setup_words() {
        const of = (setup, status, want) => texts(show(choose(make([], r => {
            r.setup = setup;
            r.limits.status = status;
        }), want), false, 32)).join(" ");
        // A broken setup is always said, also when that hides the last thing that was chosen.
        compare(of("signed_out", "failed", "5"), "Not signed in");
        compare(of("signed_out", "failed", "t"), "Not signed in today 29.9M");
        compare(of("first_run", "none", "g"), "First reading…");
        // No plan is not a fault, so who shows no limits needs no words about it.
        compare(of("ready", "no_plan", "t"), "today 29.9M");
        compare(of("ready", "no_plan", "tg"), "No plan limits today 29.9M");
        compare(of("ready", "no_plan", "5"), "No plan limits");
    }

    function test_what_stands_alone_is_in_the_middle() {
        for (const want of ["t", "tg"]) {
            const view = show(choose(normal(), want), false, 48);
            const number = all(tokensOf(view), item => item instanceof Figure)[1];
            const cell = tokensOf(view);
            compare(number.y + number.height, cell.height);  // no room kept for a bar that is not there
            verify(Math.abs(cell.mapToItem(view, 0, cell.height / 2).y - view.height / 2) <= 1);
        }
        const old = show(choose(normal(r => r.limits.stale_at = noon), "g"), false, 48);
        const age = all(old, item => item instanceof Figure)[0];
        verify(age.text.includes("old"));
        verify(Math.abs(age.mapToItem(old, 0, age.height / 2).y - old.height / 2) <= 1);
    }

    function test_cells_after_a_reset() {
        const view = show(make([limitOf("session", 95, "near", { resets_at: noon }), limitOf("weekly_all", 27)]),
            false, 32);
        compare(cells(view), [["5h", "–", null, false, 0], ["week", "27%", 27, false, 1]]);
        compare(glassOf(view).percent, 27);
    }

    function test_cells_old() {
        const view = show(make([limitOf("session", 85, "near"), limitOf("weekly_all", 50)], (r, backend) => {
            r.limits.stale_at = noon;
            backend.fail("scan", { source: "backend", code: "internal", message: "It broke." });
        }), false, 32);
        const rows = cells(view);
        compare(rows.map(row => row.slice(0, 4)), [["5h", "85%", 85, true], ["week", "50%", 50, true]]);
        verify(rows.every(row => row[4] < 0.8), "the blocks of an old reading are lower");
        const glass = glassOf(view);
        verify(glass.known);
        verify(Qt.colorEqual(glass.usedColor, Qt.alpha(glass.Kirigami.Theme.textColor, 0.6)));
        verify(tokensOf(view).old);
        verify(all(tokensOf(view), item => item instanceof Figure)[1].opacity < 1);
    }

    function test_cells_near_and_reached() {
        const view = show(make([limitOf("session", 85, "near"), limitOf("weekly_all", 100, "reached")]), false, 32);
        compare(cells(view), [["5h!", "85%", 85, false, 1], ["week!", "100%", 100, false, 1]]);
        const [near, reached] = all(view, item => item instanceof LimitCell);
        const theme = view.Kirigami.Theme;
        verify(Qt.colorEqual(colorOf(near, "fill"), theme.neutralTextColor));
        verify(Qt.colorEqual(colorOf(reached, "solid"), theme.negativeTextColor));
        compare(all(reached, item => item.objectName === "track").length, 0);  // no gaps behind it
        const glass = glassOf(view);
        compare(glass.percent, 100);
        verify(Qt.colorEqual(glass.usedColor, theme.negativeTextColor));
    }

    function test_cells_not_known() {
        const view = show(make([], r => r.usage_today = null), false, 32);
        compare(cells(view), [["5h", "–", null, false, 0], ["week", "–", null, false, 0]]);
        verify(!glassOf(view).known);
        compare(all(glassOf(view), item => /sand|grain/.test(item.objectName) && item.height > 0).length, 0);
        compare(texts(tokensOf(view)), ["today", "–"]);
    }

    function test_age_stands_on_the_line_of_the_others_data() {
        return [24, 32, 44, 60].map(size => ({ tag: size, size: size }));
    }

    function test_age_stands_on_the_line_of_the_others(data) {
        const view = show(normal(r => r.limits.stale_at = r.limits.read_at), false, data.size);
        const bottom = text => {
            const figure = all(view, item => item instanceof Figure && item.text === text)[0];
            return figure.mapToItem(view, 0, figure.height).y;
        };
        compare(bottom("2m old"), bottom("42%"));
        compare(bottom("2m old"), bottom("29.9M"));
    }

    function test_words_stand_on_the_line_of_the_tokens_data() {
        return test_age_stands_on_the_line_of_the_others_data();
    }

    function test_words_stand_on_the_line_of_the_tokens(data) {
        const view = show(make([], r => r.setup = "signed_out"), false, data.size);
        const bottom = text => {
            const figure = all(view, item => item instanceof Figure && item.text === text)[0];
            return figure.mapToItem(view, 0, figure.height).y;
        };
        compare(bottom("Not signed in"), bottom("29.9M"));
        // Alone, they are in the middle.
        const alone = show(make([], r => r.setup = "first_run"), false, data.size);
        const words = all(alone, item => item instanceof Figure && item.text !== "")[0];
        alone.summary.wantTokens = false;
        wait(20);
        verify(Math.abs(words.mapToItem(alone, 0, words.height / 2).y - alone.height / 2) <= 1);
    }

    // --- How it fits

    function test_width_does_not_jump_data() {
        return [24, 32, 44, 60].map(size => ({ tag: size, size: size }));
    }

    function test_width_does_not_jump(data) {
        const width = (a, b, level, tokens) => show(make([limitOf("session", a, level), limitOf("weekly_all", b)],
            r => r.usage_today.tokens.total = tokens), false, data.size).width;
        const first = width(1, 2, "normal", 0);
        verify(first > 100);
        compare(width(100, 2, "reached", 88800000), first);
        compare(width(1, 88, "normal", 1), first);
        const loading = show(make([], r => r.usage_today = null), false, data.size);
        compare(loading.width, first);
    }

    function test_nothing_is_cut_data() {
        const rows = [];
        for (const vertical of [false, true]) {
            for (const size of [24, 32, 44, 60]) {
                for (const points of [10, 16]) {
                    rows.push({ tag: (vertical ? "vertical " : "horizontal ") + size + " font " + points,
                        vertical: vertical, size: size, points: points });
                }
            }
        }
        return rows;
    }

    function test_nothing_is_cut(data) {
        const full = make([limitOf("session", 100, "reached"), limitOf("weekly_all", 100, "reached"),
            limitOf("weekly_scoped", 100, "reached")], r => {
                r.usage_today.tokens.total = 999400000;
                r.limits.stale_at = r.limits.read_at;
            });
        const missing = make([], r => r.setup = "claude_missing");
        const signedOut = make([], r => r.setup = "signed_out");
        const tooOld = make([], r => r.problems = [{ source: "limits", code: "claude_old", message: "m" }]);
        const fresh = make([limitOf("session", 100, "reached"), limitOf("weekly_all", 100, "reached"),
            limitOf("weekly_scoped", 100, "reached")], r => r.usage_today.tokens.total = 999400000);
        for (const summary of [full, fresh, missing, signedOut, tooOld]) {
            const view = show(summary, data.vertical, data.size, { userFont: Qt.font({ pointSize: data.points }) });
            verify(texts(view).length > 0);
            for (const text of all(view, item => item instanceof Text && item.text !== "")) {
                verify(!text.truncated, text.text + " is cut");
                verify(text.contentWidth <= text.width + 0.5, text.text + " is wider than its place");
                verify(text.font.pixelSize >= (data.size < 30 ? 7 : 8), text.text + " is too small: " + text.font.pixelSize);
            }
            for (const item of all(view, item => item instanceof Figure || item instanceof SegmentMeter
                    || item instanceof Hourglass)) {
                const at = item.mapToItem(view, 0, 0);
                verify(at.x >= 0 && at.y >= 0 && at.x + item.width <= view.width && at.y + item.height <= view.height,
                    item + " " + at + " " + item.height + " is outside the panel");
                verify(at.x % 1 === 0 && at.y % 1 === 0, item + " " + at + " is between two pixels");
            }
        }
    }

    // --- Using it

    function test_keyboard_and_mouse() {
        const view = show(normal(), false, 32);
        spy.target = view;
        spy.clear();
        compare(view.Accessible.role, Accessible.Button);
        verify(view.Accessible.name.includes("5-hour limit 42% used"));
        verify(view.activeFocusOnTab);
        view.forceActiveFocus();
        for (const key of [Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter]) {
            keyClick(key);
        }
        compare(spy.count, 3);
        compare(spy.signalArguments[0][0], true);
        keyClick(Qt.Key_A);
        compare(spy.count, 3);
        // The drop-down closes itself on the press. The click must not open it again.
        view.expanded = true;
        mousePress(view);
        view.expanded = false;
        mouseRelease(view);
        compare(spy.signalArguments[3][0], false);
    }

    // --- The drawings

    function fillWidth(meter) {
        return all(meter, item => item.objectName === "fill" || item.objectName === "solid")
            .reduce((sum, item) => sum + item.width, 0);
    }

    function test_meter() {
        const meter = createTemporaryObject(meterMaker, test, { percent: 0 });
        compare(fillWidth(meter), 0);
        meter.settled = false;
        for (const [percent, width] of [[50, 50], [42, 42], [0.1, 1], [99.9, 99], [100, 109]]) {
            meter.percent = percent;
            compare(fillWidth(meter), width);
        }
        meter.known = false;
        compare(fillWidth(meter), 0);
        // Known again: 100% is one solid bar.
        meter.known = true;
        compare(all(meter, item => item.objectName === "solid").length, 1);
    }

    function test_meter_moves_only_after_the_first_value() {
        const meter = createTemporaryObject(meterMaker, test, { known: false });
        meter.percent = 80;
        meter.known = true;
        compare(meter.shown, 80);
        wait(50);
        meter.percent = 20;
        verify(meter.shown > 20);
        tryCompare(meter, "shown", 20);
        compare(fillWidth(meter), 20);
    }

    function test_hourglass() {
        const glass = createTemporaryObject(glassMaker, test);
        glass.settled = false;
        // Percent of a full bulb, from what is drawn: the sand, and the grain below the neck
        const area = bottom => all(glass, item => item.objectName.startsWith("sand")
                && Number(item.objectName.slice(4)) > 3 === bottom || bottom && item.objectName === "grain")
            .reduce((sum, item) => sum + item.width * item.height, 0) / (14 * glass.block * glass.block) * 100;
        let grains = 0;
        for (const block of [2, 3, 5, 10, 14]) {
            glass.block = block;
            // Half a pixel in the widest row, and one pixel at the neck
            const slack = 100 * (2.5 / block + 1 / block) / 14 + 0.1;
            for (let percent = 0; percent <= 100; percent++) {
                glass.percent = percent;
                const grain = all(glass, item => item.objectName === "grain")[0];
                if (grain) {
                    grains++;
                    compare(grain.x % 1, 0);
                    compare(grain.x - 3 * block, 4 * block - grain.x - grain.width);  // in the middle
                }
                verify(Math.abs(area(true) - percent) <= slack, block + ": " + percent + " used: " + area(true));
                verify(Math.abs(area(false) - 100 + percent) <= slack, block + ": " + percent + " left: " + area(false));
            }
        }
        verify(grains > 100);
        glass.block = 10;
        glass.percent = 0.1;
        verify(glass.sand(7) > 0);
        glass.percent = 99.9;
        verify(glass.sand(3) > 0);
        glass.known = false;
        compare(area(true) + area(false), 0);
        glass.known = true;
        glass.percent = 0;
        compare(area(true), 0);
    }

    function test_figure() {
        const figure = createTemporaryObject(figureMaker, test, { text: "0", reserve: "100%", size: 40 });
        const width = figure.implicitWidth;
        figure.text = "88%";
        compare(figure.implicitWidth, width);
        verify(figure.implicitHeight < 34);  // the digits only, not the whole line
        figure.fit = 30;
        verify(figure.fittedSize < 40);
    }

    function test_a_click_opens_the_drop_down_data() {
        return ["ready", "first_run", "claude_missing", "signed_out"].map(setup => ({ tag: setup, setup: setup }));
    }

    function test_a_click_opens_the_drop_down(data) {
        const view = show(make([], r => r.setup = data.setup), false, 36);
        spy.target = view;
        spy.clear();
        mouseClick(view);
        compare(spy.count, 1);
        compare(spy.signalArguments[0][0], true);
        view.expanded = true;
        mouseClick(view);
        compare(spy.signalArguments[1][0], false);
        spy.target = null;
    }
}
