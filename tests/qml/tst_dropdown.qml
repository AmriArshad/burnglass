// The drop-down, read from what is visible in it. Looks are checked by eye, on screenshots.
import QtQuick
import QtQuick.Layouts
import QtTest
import org.kde.kirigami as Kirigami
import "../../package/contents/ui/shared"
import "../../package/contents/ui/popup"

TestCase {
    id: test
    name: "Dropdown"
    when: windowShown
    visible: true  // or no part of the drop-down counts as visible
    width: 1200
    height: 1600

    // Plasma gives these to widgets only.
    function i18n(text, ...values) {
        return values.reduce((all, value, i) => all.replace("%" + (i + 1), value), text);
    }
    function i18nc(context, text, ...values) {
        return i18n(text, ...values);
    }
    function i18np(one, many, count, ...values) {
        return i18n(count === 1 ? one : many, count, ...values);
    }

    readonly property int noon: new Date(2027, 0, 14, 12).getTime() / 1000
    readonly property int normalText: Kirigami.Theme.defaultFont.pixelSize > 0 ? Kirigami.Theme.defaultFont.pixelSize : 13

    component Fake: Backend {
        property int asked: 0
        clock: test.noon
        function run() {}
        function runDue() {}
        function checkLimitsNow() {
            asked++;
        }
    }
    Component {
        id: sceneMaker
        Item {
            readonly property alias backend: fake
            readonly property alias view: popup
            Fake {
                id: fake
            }
            PopupView {
                id: popup
                backend: fake
                width: Kirigami.Units.gridUnit * 28
                height: 1500
            }
        }
    }
    SignalSpy {
        id: closing
        signalName: "closeRequested"
    }

    function init() {
        Mocha.textSize = normalText;
    }

    function limitOf(kind, percent, level, more) {
        const label = { session: "5-hour limit", weekly_all: "Weekly limit" }[kind] || "Weekly limit, Opus";
        return Object.assign({ kind: kind, label: label, percent: percent, level: level || "normal",
            resets_at: noon + 7980 }, more);
    }
    function threeLimits() {
        return [limitOf("session", 42), limitOf("weekly_all", 27, "normal", { resets_at: noon + 3 * 86400 }),
            limitOf("weekly_scoped", 12)];
    }

    // Totals with a total that is the sum of the types
    function totals(types, usd, more) {
        const tokens = Object.assign({ input: 0, cache_read: 0, cache_write_5m: 0, cache_write_1h: 0, output: 0 }, types);
        tokens.total = Object.values(tokens).reduce((a, b) => a + b, 0);
        return Object.assign({ tokens: tokens, replies: 4310,
            cost: { usd: usd, cache_savings_usd: usd === null ? null : usd * 3, partial: usd === null,
                unpriced_tokens: usd === null ? tokens.total : 0 } }, more);
    }
    function model(name, total, usd) {
        return Object.assign({ model: name, name: name }, totals({ input: total }, usd));
    }
    function history(period, others) {
        const none = totals({}, 0, { models: [] });
        return { first_day: "2026-12-16", days: [], prices: { date: "2027-01-01", source: "made up" },
            periods: Object.assign({ "30d": period, "90d": none, "365d": none, all: none }, others) };
    }
    function usualPeriod() {
        return totals({ input: 5e6, cache_read: 900e6, cache_write_5m: 60e6, cache_write_1h: 30e6, output: 5e6 }, 500, {
            models: [model("Opus 4.1", 600e6, 300), model("Sonnet 4.5", 400e6, 200)]
        });
    }

    // change(reply, backend) can change anything before it is shown.
    function open(change, size) {
        const scene = createTemporaryObject(sceneMaker, test);
        const reply = {
            generated_at: noon, today: "2027-01-14", setup: "ready", sample: null, problems: [], usage_today: null,
            claude: { installed: true, signed_in: true, plan: "max" },
            limits: { status: "ok", read_at: noon - 120, stale_at: noon + 780, next_try_at: null, meters: threeLimits() }
        };
        scene.backend.history = history(usualPeriod());
        scene.backend.historyLoaded = true;
        if (change) {
            change(reply, scene.backend);
        }
        scene.backend.reply = reply;
        if (size) {
            scene.view.width = size.width;
            scene.view.height = size.height || 1500;
        }
        settle(scene.view);
        return scene.view;
    }
    function settle(view) {
        waitForItemPolished(view);
        wait(30);  // the layouts inside follow one frame later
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
    function texts(item) {
        return all(item, child => child instanceof Text && child.text !== "").map(child => child.text);
    }
    function named(item, name) {
        return all(item, child => child.objectName === name);
    }
    function one(item, type) {
        const found = all(item, child => child instanceof type);
        compare(found.length, 1, type + "");
        return found[0];
    }
    function has(item, text) {
        return texts(item).some(words => words.includes(text));
    }

    // --- Limits

    // Each visible limit: [name, number, percent of the bar or null, old, big]
    function limits(view) {
        return all(view, item => item instanceof LimitRow).map(row => {
            const figure = one(row, Figure);
            const bar = one(row, SegmentMeter);
            const name = all(row, item => item instanceof Text && item.text.startsWith(row.meter.label))[0];
            return [name.text, figure.text, bar.known ? bar.percent : null, bar.old, figure.size > 3 * Mocha.textSize];
        });
    }

    function test_limits_normal() {
        const view = open();
        compare(limits(view), [["5-hour limit", "42%", 42, false, true], ["Weekly limit", "27%", 27, false, false],
            ["Weekly limit, Opus", "12%", 12, false, false]]);
        const glass = one(view, Hourglass);
        compare([glass.known, glass.percent], [true, 42]);
        verify(Qt.colorEqual(glass.usedColor, Mocha.level.normal));
        const time = new Date((noon + 7980) * 1000).toLocaleTimeString(Qt.locale(), Locale.ShortFormat);
        const rows = all(view, item => item instanceof LimitRow);
        verify(texts(rows[0]).includes("resets in 2h 13m · " + time), texts(rows[0]));
        verify(texts(rows[0]).includes("used"));
        verify(has(rows[1], "resets in 3d · " + new Date((noon + 3 * 86400) * 1000).toLocaleDateString(Qt.locale(), "ddd")));
        compare(named(view, "age")[0].text, "read 2m ago");
        verify(rows[0].Accessible.name.startsWith("5-hour limit: 42% used, resets in 2h 13m"), rows[0].Accessible.name);
    }

    function test_most_pressing_first_then_the_servers_order() {
        const view = open(r => r.limits.meters = [limitOf("session", 58), limitOf("weekly_all", 100, "reached"),
            limitOf("weekly_scoped", 85, "near")]);
        compare(limits(view), [["Weekly limit!", "100%", 100, false, true], ["5-hour limit", "58%", 58, false, false],
            ["Weekly limit, Opus!", "85%", 85, false, false]]);
        const glass = one(view, Hourglass);
        compare(glass.percent, 100);
        verify(Qt.colorEqual(glass.usedColor, Mocha.level.reached));
        const rows = all(view, item => item instanceof LimitRow);
        verify(has(rows[0], "limit reached"));
        verify(Qt.colorEqual(named(rows[0], "solid")[0].color, Mocha.level.reached));
        verify(Qt.colorEqual(named(rows[2], "fill")[0].color, Mocha.level.near));
        const near = open(r => r.limits.meters = [limitOf("session", 91, "near")]);
        verify(has(near, "near the limit"));
        verify(!has(near, "reached"));
    }

    function test_reset_limit_shows_no_percent() {
        const view = open(r => r.limits.meters = [limitOf("session", 95, "near", { resets_at: noon }), limitOf("weekly_all", 27)]);
        compare(limits(view), [["Weekly limit", "27%", 27, false, true], ["5-hour limit", "–", null, false, false]]);
        verify(has(view, "has reset since the last reading"));
        verify(!has(view, "95"));
        compare(one(view, Hourglass).percent, 27);
        const row = all(view, item => item instanceof LimitRow)[1];
        verify(!row.Accessible.name.includes("95"));
    }

    function test_every_limit_has_reset() {
        const view = open(r => r.limits.meters = [limitOf("session", 95, "near", { resets_at: noon - 9 }),
            limitOf("weekly_all", 100, "reached", { resets_at: noon - 9 })]);
        compare(limits(view), [["5-hour limit", "–", null, false, true], ["Weekly limit", "–", null, false, false]]);
        verify(!one(view, Hourglass).known);
        verify(!has(view, "used"));
    }

    function test_zero_and_unknown_reset_time() {
        const view = open(r => r.limits.meters = [limitOf("session", 0, "normal", { resets_at: null })]);
        compare(limits(view), [["5-hour limit", "0%", 0, false, true]]);
        verify(one(view, Hourglass).known);
        verify(has(view, "reset time not known"));
    }

    function test_old_reading() {
        const view = open(r => {
            r.limits.read_at = noon - 3 * 3600;
            r.limits.stale_at = noon;
            r.limits.meters[0] = limitOf("session", 100, "reached");
        });
        compare(limits(view).map(row => row.slice(0, 4)), [["5-hour limit", "100%", 100, true],
            ["Weekly limit", "27%", 27, true], ["Weekly limit, Opus", "12%", 12, true]]);
        compare(named(view, "age")[0].text, "Old reading: read 3h ago");
        verify(has(view, "used at the last reading"));
        verify(!has(view, "limit reached"));
        for (const figure of all(one(view, LimitsSection), item => item instanceof Figure)) {
            verify(Qt.colorEqual(figure.color, Mocha.oldText));
        }
        verify(Qt.colorEqual(one(view, Hourglass).usedColor, Mocha.oldFill));
        verify(Qt.colorEqual(named(view, "solid")[0].color, Mocha.oldFill));
    }

    function test_without_meters_data() {
        return [
            { tag: "no plan", status: "no_plan", title: "No plan limits" },
            { tag: "empty answer", status: "ok", title: "No limits" },
            { tag: "first reading", status: "none", running: ["limits"], title: "Reading the limits…" },
            { tag: "not yet", status: "none", title: "Not read yet" },
            { tag: "failed", status: "failed", title: "No reading" }
        ];
    }
    function test_without_meters(data) {
        const view = open((r, backend) => {
            Object.assign(r.limits, { status: data.status, meters: [], read_at: null, stale_at: null });
            backend.running = data.running || [];
        });
        const section = one(view, LimitsSection);
        verify(texts(section).includes(data.title), texts(section));
        compare(limits(view), []);
        verify(!one(section, Hourglass).known);
        verify(!/\d/.test(texts(section).join(" ").replace("5-hour", "")), "no number without a reading");
        compare(named(view, "age").length, 0);
    }

    function test_before_any_answer() {
        const scene = createTemporaryObject(sceneMaker, test);
        settle(scene.view);
        verify(texts(scene.view).includes("Loading…"));
        verify(!one(scene.view, Hourglass).known);
        scene.backend.fail("snapshot", { source: "backend", code: "internal", message: "It broke." });
        settle(scene.view);
        verify(texts(scene.view).includes("Not working"));
        compare(named(scene.view, "problem").map(item => item.text), ["It broke."]);
        compare(all(scene.view, item => item instanceof TotalsSection || item instanceof ModelsSection
            || item instanceof HistorySection).length, 0);
    }

    // --- Setup and problems

    function test_setup_and_old_reading() {
        const problem = { source: "limits", code: "signed_out", message: "Claude Code is not signed in." };
        const signedOut = change => open(r => {
            r.setup = "signed_out";
            r.problems = [problem];
            r.limits.status = "failed";
            if (change) {
                change(r);
            }
        });
        const old = signedOut();
        const setup = one(old, SetupView);
        const section = one(old, LimitsSection);
        verify(setup.mapToItem(old, 0, 0).y < section.mapToItem(old, 0, 0).y);
        compare(named(old, "problem").length, 0);  // the setup part says it
        compare(named(old, "retry").length, 0);
        const none = signedOut(r => r.limits.meters = []);
        one(none, SetupView);
        compare(all(none, item => item instanceof LimitsSection).length, 0);
        compare(all(open(), item => item instanceof SetupView).length, 0);
    }

    function test_an_old_claude_is_said_once() {
        const old = meters => open(r => {
            r.problems = [{ source: "limits", code: "claude_old", message: "Too old." },
                { source: "archive", code: "archive_unreadable", message: "No." }];
            r.limits.status = "failed";
            r.limits.meters = meters;
        });
        const empty = old([]);
        one(empty, SetupView);
        compare(all(empty, item => item instanceof LimitsSection).length, 0);  // else two hourglasses
        compare(named(empty, "problem").map(item => item.text), ["No."]);
        compare(named(empty, "retry").length, 0);
        const reading = old(threeLimits());
        one(reading, SetupView);
        one(reading, LimitsSection);
        compare(all(reading, item => item instanceof Hourglass).length, 1);
    }

    function test_a_sign_in_that_worked_is_said_above_the_limits() {
        const view = open((r, backend) => backend.signInResult = { result: "done", command: "" });
        one(view, SetupView);
        one(view, LimitsSection);
        verify(texts(view).includes("Signed in"));
        view.backend.signInResult = null;
        settle(view);
        compare(all(view, item => item instanceof SetupView).length, 0);
    }

    function test_problems_and_trying_again() {
        const with_ = code => open(r => r.problems = [{ source: "limits", code: code, message: "<b>Why</b> " + code }]);
        for (const code of ["claude_timeout", "no_report"]) {
            const view = with_(code);
            const text = named(view, "problem")[0];
            compare(text.text, "<b>Why</b> " + code);
            compare(text.textFormat, Text.PlainText);
            const button = named(view, "retry")[0];
            mouseClick(button);
            compare(view.backend.asked, 1);
            button.forceActiveFocus();
            keyClick(Qt.Key_Return);
            keyClick(Qt.Key_Space);
            compare(view.backend.asked, 3);
            view.backend.running = ["limits"];
            compare(button.text, "Reading the limits…");
            mouseClick(button);
            compare(view.backend.asked, 3);
        }
        compare(named(with_("rate_limited"), "retry").length, 0);
        const other = open(r => r.problems = [{ source: "archive", code: "archive_unreadable", message: "No." }]);
        compare(named(other, "problem").length, 1);
        compare(named(other, "retry").length, 0);
        const crashed = open((r, backend) =>
            backend.fail("limits", { source: "backend", code: "internal", message: "It broke." }));
        compare(named(crashed, "retry").length, 1);
    }

    function test_keys_still_work_after_the_button_went() {
        const view = open(r => r.problems = [{ source: "limits", code: "no_report", message: "No." }]);
        const button = named(view, "retry")[0];
        button.forceActiveFocus();
        verify(button.activeFocus);
        view.backend.reply = Object.assign({}, view.backend.reply, { problems: [] });
        settle(view);
        verify(!button.visible);
        closing.target = view;
        closing.clear();
        keyClick(Qt.Key_Escape);
        compare(closing.count, 1);
    }

    // --- Totals

    // {label: number} of every total
    function numbers(view) {
        const result = {};
        for (const figure of all(one(view, TotalsSection), item => item instanceof Figure)) {
            result[texts(figure.parent)[0]] = figure.text;
        }
        return result;
    }

    function test_totals() {
        const view = open();
        compare(numbers(view), { "Input": "5.0M", "Cache read": "900M", "Cache write": "90.0M", "Output": "5.0M",
            "Replies": "4,310", "Estimated cost": "$500.00", "Estimated cache savings": "$1,500" });
        const order = ["input", "cache_read", "cache_write_5m", "cache_write_1h", "output"];
        compare(named(view, "swatch").map(item => item.color.toString()), order.map(type => Mocha.tokenType[type].toString()));
        const stack = named(view, "stack")[0];
        const parts = all(stack, item => item.objectName !== "");
        compare(parts.map(item => item.objectName), order);
        const width = parts.reduce((sum, item) => sum + item.width, 0);
        compare(width + 2 * 4, stack.width);
        for (const [i, share] of [0.005, 0.9, 0.06, 0.03, 0.005].entries()) {
            verify(Qt.colorEqual(parts[i].color, Mocha.tokenType[order[i]]));
            verify(Math.abs(parts[i].width - share * width) <= 4, order[i] + " is " + parts[i].width + " of " + width);
            verify(parts[i].width >= 3 && parts[i].width % 1 === 0);
        }
        verify(!has(view, "no price"));
    }

    function test_totals_partial_cost() {
        const period = usualPeriod();
        period.cost = { usd: 1001.99, cache_savings_usd: -2.5, partial: true, unpriced_tokens: 64e6 };
        const view = open((r, backend) => backend.history = history(period));
        const shown = numbers(view);
        compare(shown["Estimated cost, partial"], "≥$1,001");
        compare(shown["Estimated cache savings"], "−$2.50");
        verify(has(view, "The cost and the savings leave out 64.0M tokens"));
        period.cost = { usd: 1001.99, cache_savings_usd: null, partial: true, unpriced_tokens: 64e6 };
        verify(has(open((r, backend) => backend.history = history(period)), "The cost leaves out 64.0M tokens"));
        period.cost = { usd: null, cache_savings_usd: null, partial: true, unpriced_tokens: 1e9 };
        const none = open((r, backend) => backend.history = history(period));
        compare(numbers(none)["Estimated cost"], "no price");
        verify(!("Estimated cache savings" in numbers(none)));
        verify(!has(one(none, TotalsSection), "$"));
    }

    function test_only_one_type() {
        const view = open((r, backend) => backend.history = history(totals({ output: 7 }, 0.001, { models: [] })));
        const stack = named(view, "stack")[0];
        compare(all(stack, item => item.objectName !== "").map(item => [item.objectName, item.width]), [["output", stack.width]]);
        compare(numbers(view).Input, "0");
        compare(numbers(view)["Estimated cost"], "<$0.01");
    }

    function test_period_and_unit() {
        const view = open((r, backend) => backend.history = history(usualPeriod(), {
            "90d": totals({ input: 10e6, output: 10e6 }, 9, { models: [model("Cheap", 15e6, 1), model("Dear", 5e6, 8)] })
        }));
        const section = one(view, HistorySection);
        section.period = "90d";
        settle(view);
        compare(numbers(view).Input, "10.0M");
        compare(models(view).map(row => row[0]), ["Cheap", "Dear"]);
        section.unit = "cost";
        settle(view);
        // The heading of the history has the cost now, so the total moves here.
        compare(numbers(view)["All tokens"], "20.0M");
        verify(!("Estimated cost" in numbers(view)));
        compare(models(view).map(row => row.slice(0, 3)), [["Dear", 800 / 9, "89%"], ["Cheap", 100 / 9, "11%"]]);
    }

    function test_no_history_data() {
        return [{ tag: "loading", loaded: false }, { tag: "not known", loaded: true },
            { tag: "nothing yet", loaded: true, empty: true }];
    }
    function test_no_history(data) {
        const view = open((r, backend) => {
            backend.historyLoaded = data.loaded;
            backend.history = data.empty ? Object.assign(history(totals({}, 0, { models: [] })), { first_day: null }) : null;
        });
        compare(all(view, item => item instanceof TotalsSection || item instanceof ModelsSection).length, 0);
        compare(limits(view).length, 3);
        // No two lines one after the other
        const lines = all(view, item => item.implicitHeight === 1 && Qt.colorEqual(item.color, Mocha.line));
        compare(lines.length, 3);
    }

    function test_empty_period() {
        const view = open((r, backend) => backend.history = history(totals({}, 0, { models: [] }), { all: usualPeriod() }));
        compare(texts(one(view, TotalsSection)), ["No replies in this period."]);
        compare(all(view, item => item instanceof ModelsSection).length, 0);
        one(view, HistorySection).period = "all";
        settle(view);
        compare(numbers(view).Input, "5.0M");
        one(view, ModelsSection);
    }

    // --- Models: [name, percent of the bar or null, share, tokens, cost], from top to bottom
    function models(view) {
        const section = one(view, ModelsSection);
        const bars = all(section, item => item instanceof SegmentMeter);
        const column = name => named(section, name);
        return column("name").map((item, i) => {
            const cells = [column("share")[i], column("tokens")[i], column("cost")[i]];
            const middle = cell => cell.mapToItem(section, 0, cell.height / 2).y;
            for (const cell of cells.concat(bars[i])) {
                verify(Math.abs(middle(cell) - middle(item)) <= 1, item.text + " is not on one line");
            }
            return [item.text, bars[i].known ? bars[i].percent : null].concat(cells.map(cell => cell.text));
        });
    }

    function test_models() {
        const view = open();
        compare(models(view), [["Opus 4.1", 60, "60%", "600M", "$300.00"], ["Sonnet 4.5", 40, "40%", "400M", "$200.00"]]);
        for (const bar of all(one(view, ModelsSection), item => item instanceof SegmentMeter)) {
            verify(Qt.colorEqual(bar.fillColor, Mocha.accent));
        }
        verify(has(view, "Share of tokens"));
        compare(named(view, "name")[0].Accessible.name,
            "Opus 4.1: 600,000,000 tokens, estimated cost $300.00, share 60%");
    }

    function test_model_without_a_price() {
        const period = totals({ input: 1000e6 }, 30, { models: [model("New 9", 999e6, null), model("Tiny 1", 1e6, 30)] });
        period.cost.partial = true;
        const view = open((r, backend) => backend.history = history(period));
        compare(models(view), [["New 9", 99.9, "99%", "999M", "no price"], ["Tiny 1", 0.1, "<1%", "1.0M", "$30.00"]]);
        one(view, HistorySection).unit = "cost";
        settle(view);
        compare(models(view), [["Tiny 1", 100, "100%", "1.0M", "$30.00"], ["New 9", null, "–", "999M", "no price"]]);
        verify(has(view, "Share of known cost"));
    }

    // --- The quiet line

    function test_quiet_line() {
        const text = named(open(), "quiet")[0].text;
        verify(text.includes("on this computer only"));
        verify(text.includes("estimate at API list prices of " + new Date(2027, 0, 1).toLocaleDateString(Qt.locale(), "d MMM yyyy")));
        verify(text.includes("not a bill"));
        const none = named(open((r, backend) => backend.history = Object.assign(history(usualPeriod()), { prices: null })), "quiet")[0].text;
        verify(!none.includes("prices"));
    }

    // --- Using it

    function test_keys() {
        const view = open(null, { width: 500, height: 300 });
        const scroll = named(view, "scroll")[0];
        closing.target = view;
        closing.clear();
        view.forceActiveFocus();
        const end = scroll.contentHeight - scroll.height;
        verify(end > 100);
        for (const [key, check] of [[Qt.Key_Up, y => y === 0], [Qt.Key_Down, y => y > 0 && y < 100],
                [Qt.Key_End, y => Math.abs(y - end) <= 1], [Qt.Key_PageUp, y => y > 0 && y < end - 100],
                [Qt.Key_Home, y => y === 0], [Qt.Key_PageDown, y => y > 100]]) {
            keyClick(key);
            verify(check(scroll.contentY), "key " + key + " went to " + scroll.contentY);
        }
        compare(closing.count, 0);
        keyClick(Qt.Key_Escape);
        compare(closing.count, 1);
    }

    function test_focus_is_scrolled_into_view() {
        const view = open(r => r.problems = [{ source: "limits", code: "no_report", message: "No." }], { width: 500, height: 300 });
        const scroll = named(view, "scroll")[0];
        view.forceActiveFocus();
        keyClick(Qt.Key_End);
        const button = named(view, "retry")[0];
        button.forceActiveFocus();
        const y = button.mapToItem(scroll, 0, 0).y;
        verify(y >= 0 && y + button.height <= scroll.height, "the button is at " + y);
    }

    // --- How it fits

    function test_everything_fits_data() {
        const row = (width, size) => ({ tag: width + ", font " + size, width: width, size: size });
        return [10, 13, 21, 28].map(size => row("narrowest", size))
            .concat([10, 13, 21, 28].map(size => row("usual", size)))
            .concat(row("too narrow", 21));  // as with a font or words that are wider than ours
    }
    function test_everything_fits(data) {
        Mocha.textSize = data.size;
        const long = "<b>A</b> model name that goes on and on, much further than anybody would ever write";
        const names = ["Opus 4.1", long, "Sonnet 4.5", "Haiku 4.5", "A 1", "B 2", "C 3", "D 4", "E 5"];
        const period = Object.assign(usualPeriod(), {
            replies: 1234567, models: names.map((name, i) => model(name, 2e8 / (i + 1), i === 3 ? null : 99999 / (i + 1)))
        });
        period.cost = { usd: 123456.7, cache_savings_usd: 654321, partial: true, unpriced_tokens: 64e6 };
        const reached = (r, backend) => {
            backend.history = history(period);
            r.sample = "normal";
            r.limits.meters = [limitOf("session", 100, "reached"), limitOf("weekly_all", 100, "reached", { resets_at: noon + 86399 * 6 }),
                limitOf("weekly_scoped", 99, "near", { label: "Weekly limit, " + long })];
        };
        const old = (r, backend) => {
            reached(r, backend);
            Object.assign(r.limits, { read_at: noon - 99 * 3600, stale_at: noon });
            r.limits.meters[1].resets_at = noon;
            r.problems = [{ source: "limits", code: "no_report", message: long }];
        };
        const noPlan = r => Object.assign(r.limits, { status: "no_plan", meters: [], read_at: null });
        for (const change of [reached, old, noPlan]) {
            const view = open(change, { width: 500, height: 3000 });
            view.width = data.width === "usual" ? view.Layout.preferredWidth
                : data.width === "narrowest" ? view.Layout.minimumWidth : Kirigami.Units.gridUnit * 22;
            settle(view);
            const right = view.width - Mocha.margin;
            for (const item of all(one(view, LimitsSection).parent, item => item instanceof Text && item.text !== ""
                    || item instanceof SegmentMeter || item instanceof Hourglass || item.objectName === "swatch")) {
                const at = item.mapToItem(view, 0, 0);
                const what = (item.text || item) + " at " + at.x + ", width " + item.width;
                verify(at.x >= 0 && at.x + item.width <= right + 0.5, what + " is outside");
                if (item instanceof Text) {
                    compare(item.truncated, item.text.includes(long) && item.maximumLineCount === 1, what);
                    verify(!item.text.includes(long) || item.textFormat === Text.PlainText, what);
                    verify(item.contentWidth <= item.width + 0.5, what + " is wider than its place: " + item.contentWidth);
                } else {
                    verify(at.x % 1 === 0 && at.y % 1 === 0, what + " " + at.y + " is between two pixels");
                }
            }
        }
    }

    // What Plasma does when a hint changes. It saves the height too, and after a restart it follows
    // only the lowest and the highest one. In both cases an older height can still come back.
    function follow(view) {
        const layout = view.Layout;
        layout.minimumHeightChanged.connect(() => view.height = Math.max(view.height, layout.minimumHeight));
        layout.maximumHeightChanged.connect(() => view.height = Math.min(view.height, layout.maximumHeight));
    }

    function test_an_old_height_does_not_stay() {
        const view = open();
        const wanted = view.Layout.preferredHeight;
        verify(wanted > 400);
        compare(view.Layout.minimumHeight, wanted);  // or a height that Plasma saved would win
        compare(view.Layout.maximumHeight, wanted);
        follow(view);
        for (const old of [300, 1400, 300, 1400]) {
            view.height = old;
            tryCompare(view, "height", wanted);
            view.asked = 0;  // as after any change of the content
        }
    }

    function test_it_stops_asking_on_a_screen_that_is_too_low() {
        const view = open();
        const wanted = view.Layout.preferredHeight;
        for (let height = 290; height > 180; height -= 10) {
            view.height = height;
            wait(1);
        }
        compare(view.asked, 4);
        compare(view.Layout.minimumHeight, wanted);
        compare(view.Layout.maximumHeight, wanted);
    }

    function test_height_follows_the_history() {
        const nothing = Object.assign(history(totals({}, 0, { models: [] })), { first_day: null });
        const view = open((r, backend) => backend.history = nothing);
        follow(view);
        view.height = view.Layout.preferredHeight;
        const low = view.height;
        view.backend.history = history(usualPeriod());
        tryVerify(() => view.height > low + 100 && view.height === view.Layout.preferredHeight);
        view.backend.history = nothing;
        tryCompare(view, "height", low);
    }

    function test_texts_do_not_touch() {
        for (const units of [22, 28]) {
            const view = open(null, { width: Kirigami.Units.gridUnit * units });
            const boxes = all(view, item => item instanceof Text && item.text !== "").map(item => {
                const at = item.mapToItem(view, 0, 0);
                // Lines may overlap in their empty parts above and below, so look at the middle only.
                return [item.text, at.x, at.y + item.height * 0.4, at.x + item.contentWidth, at.y + item.height * 0.6];
            });
            for (const [i, a] of boxes.entries()) {
                for (const b of boxes.slice(i + 1)) {
                    verify(a[3] <= b[1] || b[3] <= a[1] || a[4] <= b[2] || b[4] <= a[2], a[0] + " is on top of " + b[0]);
                }
            }
        }
    }
}
