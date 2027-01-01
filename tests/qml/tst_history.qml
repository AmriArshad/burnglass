// The history graph: its sums, its words and what is drawn.
import QtQuick
import QtTest
import "../../package/contents/ui/shared"
import "../../package/contents/ui/popup"
import "../../package/contents/ui/popup/History.js" as History

TestCase {
    id: test
    name: "History"
    when: windowShown
    visible: true
    width: 900
    height: 500

    // Plasma gives these to widgets only.
    function i18n(text, ...values) {
        return values.reduce((all, value, i) => all.replace("%" + (i + 1), value), text);
    }

    readonly property var english: Qt.locale("en_GB")

    function init() {
        failOnWarning(/./);
        mouseMove(test, 890, 490);  // the last test left the pointer on its graph
    }

    Component {
        id: sectionMaker
        HistorySection {
            width: 468
            backend: Backend {
                function run() {}
                function runDue() {}
            }
        }
    }

    // Made-up days: amount(index) gives tokens, or [tokens, usd or null, unpriced tokens].
    function makeHistory(first, count, amount) {
        const days = [];
        for (let i = 0; i < count; i++) {
            const made = [].concat(amount(i));
            const tokens = made[0], usd = made.length > 1 ? made[1] : tokens / 1e6, unpriced = made[2] || 0;
            const part = first.split("-").map(Number);
            days.push({
                day: new Date(Date.UTC(part[0], part[1] - 1, part[2] + i)).toISOString().slice(0, 10),
                tokens: { total: tokens }, cost: { usd: usd, partial: unpriced > 0, unpriced_tokens: unpriced }
            });
        }
        const to = days.length ? days[count - 1].day : "2027-01-14";
        const end = Date.parse(to + "T00:00:00Z");
        const periods = {};
        for (const [name, length] of [["30d", 30], ["90d", 90], ["365d", 365], ["all", 0]]) {
            const from = length ? new Date(end - (length - 1) * 86400000).toISOString().slice(0, 10) : days.length ? first : to;
            const inside = days.filter(d => d.day >= from);
            const unpriced = inside.reduce((sum, d) => sum + d.cost.unpriced_tokens, 0);
            const priced = inside.some(d => d.cost.usd !== null && d.tokens.total > 0);
            periods[name] = {
                from: from, to: to,
                tokens: { total: inside.reduce((sum, d) => sum + d.tokens.total, 0) },
                cost: {
                    usd: priced || !unpriced ? Number(inside.reduce((sum, d) => sum + (d.cost.usd || 0), 0).toFixed(6)) : null,
                    partial: unpriced > 0, unpriced_tokens: unpriced
                }
            };
        }
        return { first_day: days.length ? first : null, prices: null, periods: periods, days: days };
    }

    function varied(i) {
        return i % 6 === 5 ? 0 : 1000003 + (i * 7919 % 101) * 300007;
    }

    function make(history, more) {
        const section = createTemporaryObject(sectionMaker, test, more || {});
        section.backend.history = history;
        section.backend.historyLoaded = true;
        settle(section);
        return section;
    }
    function settle(section) {
        waitForItemPolished(section);
        wait(20);
    }

    function all(item, name, found) {
        found = found || [];
        for (const child of item.children) {
            if (child.visible) {
                if (child.objectName === name) {
                    found.push(child);
                }
                all(child, name, found);
            }
        }
        return found;
    }
    function one(section, name) {
        const found = all(section, name);
        compare(found.length, 1, name);
        return found[0];
    }
    function graphOf(section) {
        return all(section, "ground")[0].parent;
    }
    function shown(section, name) {
        return all(section, name).length > 0;
    }

    function test_sums_equal_the_periods_data() {
        return [
            { tag: "days", first: "2025-12-11", count: 400, room: 468, step: "day" },
            { tag: "as many days as pixels", first: "2025-12-11", count: 400, room: 400, step: "day" },
            { tag: "weeks", first: "2025-12-11", count: 400, room: 399, step: "week" },
            { tag: "five years", first: "2022-01-15", count: 1826, room: 468, step: "week" },
            { tag: "as many weeks as pixels", first: "2022-01-15", count: 1826, room: 261, step: "week" },
            { tag: "months", first: "2022-01-15", count: 1826, room: 260, step: "month" }
        ];
    }
    function test_sums_equal_the_periods(data) {
        const history = makeHistory(data.first, data.count, i => i % 50 === 7 ? [varied(i), null, varied(i)]
            : i % 50 === 8 ? [varied(i), 0.1, 77] : [varied(i), (i * 37 % 1000) / 1000 + 0.000001]);
        for (const period of ["30d", "90d", "365d", "all"]) {
            const grouped = History.group(history, period, data.room);
            const want = history.periods[period];
            if (period === "all") {
                compare(grouped.step, data.step);
                verify(grouped.columns.length <= data.room);
            }
            const columns = grouped.columns;
            compare(columns.reduce((sum, c) => sum + c.tokens, 0), want.tokens.total);
            compare(Math.round(columns.reduce((sum, c) => sum + (c.cost.usd || 0), 0) * 1e6), Math.round(want.cost.usd * 1e6));
            compare(columns.some(c => c.cost.partial), want.cost.partial);
            compare(columns[0].from, want.from);
            compare(columns[columns.length - 1].to, want.to);
            // No day is missing and none is there twice, also where the clock changes.
            for (let i = 1; i < columns.length; i++) {
                compare(History.serial(columns[i].from), History.serial(columns[i - 1].to) + 1);
            }
        }
    }

    function test_weeks_end_today_and_months_follow_the_calendar() {
        const history = makeHistory("2022-01-15", 1826, () => 10);
        const weeks = History.group(history, "all", 300).columns;
        verify(weeks.slice(1).every(c => c.tokens === 70));
        compare(weeks[0].tokens, 1826 % 7 * 10);
        const months = History.group(history, "all", 100).columns;
        compare(months.length, 61);
        compare(months[1].from + months[1].to, "2022-02-012022-02-28");
        compare(months[60].from + months[60].to, "2027-01-012027-01-14");
    }

    // The clock in the tests changes on these days; run.sh sets the zone.
    function test_days_of_23_and_25_hours() {
        compare(new Date(2026, 2, 29).getTimezoneOffset() - new Date(2026, 2, 30).getTimezoneOffset(), 60);
        // The axis before the history starts is counted here, not by the script.
        for (const [first, to] of [["2026-04-02", "2026-04-04"], ["2026-10-28", "2026-10-30"]]) {
            const columns = History.group(makeHistory(first, 3, () => 1), "30d", 400).columns;
            compare(columns.length, 30);
            compare(new Set(columns.map(c => c.from)).size, 30);
            compare(columns[29].to, to);
        }
        compare(History.dateText("2026-03-29", "ddd d MMM", english), "Sun 29 Mar");
        compare(History.dateText("2026-10-25", "ddd d MMM", english), "Sun 25 Oct");
    }

    function test_cost_without_a_price() {
        const history = makeHistory("2026-12-01", 45, i => [[10, null, 10], [0, 0, 0], [20, 1.25, 5]][i % 3]);
        const day = History.group(history, "all", 400).columns;
        compare(day[0].cost, { usd: null, partial: true });  // used, price not known: not zero
        compare(day[1].cost, { usd: 0, partial: false });
        compare(day[2].cost, { usd: 1.25, partial: true });
        // A group of days without any price is not "$0", also with unused days in it.
        const unpriced = makeHistory("2026-12-01", 45, i => i % 2 ? [0, 0, 0] : [10, null, 10]);
        verify(History.group(unpriced, "all", 10).columns.every(c => c.cost.usd === null && c.cost.partial));
    }

    function test_scale() {
        const top = (most, unit) => History.scaleTop([{ known: true, tokens: most, cost: { usd: most } }], unit || "tokens");
        const text = (most, unit) => History.scaleText(top(most, unit), unit || "tokens");
        compare(top(0), 0);
        compare(text(1), "10");
        compare(text(10), "10");
        compare(text(11), "15");
        compare(text(950), "1K");
        compare(text(1400), "1.5K");
        compare(text(36.1e6), "40M");
        compare(text(40e6), "40M");
        compare(text(40e6 + 1), "50M");
        compare(text(0.001, "cost"), "$0.01");
        compare(text(0.012, "cost"), "$0.015");
        compare(text(0.06, "cost"), "$0.06");
        compare(text(0.13, "cost"), "$0.15");
        compare(text(1.2, "cost"), "$1.50");
        compare(text(77, "cost"), "$80");
        compare(text(1400, "cost"), "$1,500");
        for (let most = 11; most < 1e13; most *= 1.37) {
            verify(top(most) >= most && top(most) < most * 1.6, most + ": " + top(most));
        }
    }

    function test_names() {
        const name = (from, to, step, year) => History.columnText({ from: from, to: to }, step, year, english);
        compare(name("2027-01-12", "2027-01-12", "day", false), "Tue 12 Jan");
        compare(name("2027-01-12", "2027-01-12", "day", true), "Tue 12 Jan 2027");
        compare(name("2027-01-04", "2027-01-10", "week"), "4 – 10 Jan 2027");
        compare(name("2026-08-31", "2026-09-06", "week"), "31 Aug – 6 Sept 2026");
        compare(name("2026-12-28", "2027-01-03", "week"), "28 Dec 2026 – 3 Jan 2027");
        compare(name("2024-02-01", "2024-02-29", "month"), "Feb 2024");
        compare(name("2024-02-01", "2024-02-28", "month"), "1 – 28 Feb 2024");  // not the whole month
        compare(name("2024-02-29", "2024-02-29", "month"), "29 Feb 2024");
    }

    function test_steps_are_true_and_on_whole_pixels() {
        const section = make(makeHistory("2025-12-11", 400, varied));
        const graph = graphOf(section);
        for (const width of [360, 468, 611]) {
            for (const period of ["30d", "90d", "365d", "all"]) {
                section.width = width;
                section.period = period;
                settle(section);
                const columns = section.columns;
                const used = columns.filter(c => c.tokens > 0);
                const drawn = all(section, "column");
                compare(drawn.length, used.length);
                const ground = one(section, "ground").y, line = one(section, "scaleLine");
                const full = ground - (line.y + line.height);
                let end = 0;
                drawn.forEach((step, i) => {
                    compare(step.x % 1 + step.y % 1 + step.width % 1 + step.height % 1, 0);
                    verify(step.x >= end && step.width >= 1);
                    end = step.x + step.width;
                    compare(step.y + step.height, ground);  // from zero
                    fuzzyCompare(step.height, used[i].tokens / graph.most * full, 1);
                });
                compare(end, width);
                compare(graph.width, width);
            }
        }
    }

    function test_hover_gives_the_day_and_its_exact_number() {
        const history = makeHistory("2025-12-11", 400, varied);
        const section = make(history);
        const graph = graphOf(section);
        const total = one(section, "heading").text;
        compare(total, Format.tokens(history.periods["30d"].tokens.total) + " tokens");
        verify(!shown(section, "marker"));
        for (const [period, step] of [["30d", 5], ["365d", 31]]) {
            section.period = period;
            settle(section);
            const days = history.days.slice(-Number(period.slice(0, -1)));
            for (let i = 0; i < days.length; i += step) {
                mouseMove(graph, graph.edge(i) + Math.floor(graph.columnWidth(i) / 2), 40);
                compare(section.marked.from, days[i].day);
                verify(one(section, "heading").text.endsWith(" · " + (days[i].tokens.total).toLocaleString(Qt.locale("en_US"), "f", 0) + " tokens"));
                const line = one(section, "marker");
                verify(line.x >= graph.edge(i) && line.x < graph.edge(i) + graph.columnWidth(i));
            }
        }
        section.unit = "cost";
        verify(/· \$\d+\.\d\d estimated$/.test(one(section, "heading").text));
        section.unit = "tokens";
        section.period = "30d";
        mouseMove(graph, 3, 40);
        mouseMove(section, 3, section.height + 30);
        compare(one(section, "heading").text, total);
        verify(!shown(section, "marker"));
    }

    function test_every_pixel_names_the_step_under_it() {
        const section = make(makeHistory("2026-01-15", 365, varied), { period: "365d" });
        const graph = graphOf(section);
        for (let x = 0; x < graph.width; x += 0.25) {
            graph.markAt(x);
            verify(x >= graph.edge(graph.marked) && x < graph.edge(graph.marked + 1), x);
        }
    }

    function test_keyboard() {
        const section = make(makeHistory("2026-12-30", 16, varied));
        const graph = graphOf(section);
        const choice = value => one(section, "choice-" + value).parent;
        choice("30d").forceActiveFocus(Qt.TabFocusReason);
        compare(all(section, "focus").length, 1);
        keyClick(Qt.Key_Right);
        compare(section.period, "90d");
        keyClick(Qt.Key_Left);
        keyClick(Qt.Key_Left);
        compare(section.period, "30d");
        keyClick(Qt.Key_Tab);
        keyClick(Qt.Key_Right);
        compare(section.unit, "cost");
        keyClick(Qt.Key_Left);
        compare(section.unit, "tokens");
        keyClick(Qt.Key_Tab);
        verify(graph.activeFocus);
        keyClick(Qt.Key_Left);
        compare(section.marked.from, "2027-01-14");
        keyClick(Qt.Key_Left);
        compare(section.marked.from, "2027-01-13");
        keyClick(Qt.Key_Right);
        keyClick(Qt.Key_Right);
        compare(section.marked.from, "2027-01-14");
        keyClick(Qt.Key_Home);
        compare(section.marked.from, "2026-12-30");  // not into the time before the history
        keyClick(Qt.Key_Left);
        compare(section.marked.from, "2026-12-30");
        keyClick(Qt.Key_Escape);
        compare(section.marked, null);
        keyClick(Qt.Key_End);
        compare(section.marked.from, "2027-01-14");
        keyClick(Qt.Key_Backtab);
        compare(section.marked, null);
    }

    function test_a_resting_pointer_does_not_undo_a_key() {
        const section = make(makeHistory("2025-12-11", 400, varied));
        const graph = graphOf(section);
        mouseClick(graph, 100, 40);
        const day = section.marked.from;  // also without a pointer that hovers, as with a finger
        mouseMove(graph, 100, 40);
        keyClick(Qt.Key_Left);
        mouseMove(graph, 100, 40);  // Plasma repeats the place of a pointer that rests
        wait(20);
        verify(section.marked.from < day);
        keyClick(Qt.Key_Escape);
        mouseMove(graph, 100, 40);
        wait(20);
        compare(section.marked, null);
        mouseMove(graph, 101, 40);
        compare(section.marked.from, day);
    }

    function test_choices_by_mouse() {
        const section = make(makeHistory("2025-12-11", 400, varied));
        mouseClick(one(section, "choice-all"));
        compare(section.period, "all");
        mouseClick(one(section, "choice-cost"));
        compare(section.unit, "cost");
        compare(all(section, "underline").map(line => line.parent.objectName).join(), "choice-all,choice-cost");
        verify(!shown(section, "focus"));
    }

    function test_new_data_keeps_the_marked_day() {
        const section = make(makeHistory("2026-10-01", 105, varied));
        graphOf(section).markIndex(20);
        const day = section.marked.from;
        section.backend.history = makeHistory("2026-10-01", 106, varied);
        compare(section.marked.from, day);
        section.period = "90d";
        compare(section.marked, null);
    }

    function test_incomplete_period() {
        const section = make(makeHistory("2027-01-05", 10, () => 1000));
        compare(one(section, "starts").text, "history starts 5 Jan");
        compare(all(section, "column").length, 10);
        compare(section.columns.length, 30);
        compare(one(section, "ground").x, graphOf(section).edge(20));  // no line where nothing is known
        mouseMove(graphOf(section), 5, 40);
        verify(one(section, "heading").text.endsWith(" · no history"));
        verify(!shown(section, "starts"));
        mouseMove(section, 3, section.height + 30);
        section.period = "all";
        settle(section);
        verify(!shown(section, "starts"));
        compare(section.columns.length, 10);
        compare(one(section, "from").text, "5 Jan");
    }

    function test_few_days_of_all_time() {
        const section = make(makeHistory("2027-01-12", 3, () => 1000), { period: "all" });
        compare(section.columns.length, 7);  // three days do not become huge blocks
        compare(one(section, "from").text, "8 Jan");
        compare(one(section, "starts").text, "history starts 12 Jan");
    }

    function test_first_group_is_partly_known() {
        const week = History.group(makeHistory("2026-12-30", 16, () => 1), "90d", 20);
        compare(week.step, "week");
        const known = week.columns.filter(c => c.known);
        compare(known.map(c => c.from + " " + c.tokens), ["2026-12-30 2", "2027-01-01 7", "2027-01-08 7"]);
        const month = History.group(makeHistory("2026-12-30", 16, () => 1), "365d", 20);
        compare(month.step, "month");
        compare(month.columns.filter(c => c.known)[0].from, "2026-12-30");
        // The first step begins with the history, the axis does not.
        const edge = History.group(makeHistory("2026-10-19", 88, () => 1), "90d", 20);
        compare(edge.columns[0].from + edge.from, "2026-10-192026-10-17");
    }

    function test_one_day() {
        const section = make(makeHistory("2027-01-14", 1, () => 1), { period: "all" });
        compare(all(section, "column").length, 1);
        compare(one(section, "heading").text, "1 token");
        compare(one(section, "to").text, "14 Jan");
    }

    function test_no_use_at_all_in_the_period() {
        const section = make(makeHistory("2026-10-01", 106, i => i < 20 ? 500 : 0));
        compare(one(section, "heading").text, "0 tokens");
        compare(one(section, "nothing").text, "No use in this period");
        verify(!shown(section, "scale") && !shown(section, "column") && shown(section, "ground"));
        section.period = "all";
        verify(!shown(section, "nothing") && shown(section, "scale"));
    }

    function test_one_huge_day_hides_no_other() {
        const section = make(makeHistory("2026-12-16", 30, i => i === 10 ? 4e9 : 3));
        const heights = all(section, "column").map(step => step.height);
        compare(heights.length, 30);
        verify(heights.every((height, i) => i === 10 ? height > 80 : height === 1));
        compare(one(section, "scale").text, "4B");
    }

    function test_dots_for_missing_prices() {
        const section = make(makeHistory("2026-12-16", 30, i => i === 3 ? [50, null, 50] : i === 8 ? [70, 2, 20] : [60, 1]));
        verify(!shown(section, "dot") && !shown(section, "dotKey"));
        section.unit = "cost";
        settle(section);
        const graph = graphOf(section);
        const dots = all(section, "dot");
        compare(dots.length, 2);
        compare(all(section, "column").length, 29);  // no step that looks like a price
        verify(shown(section, "dotKey"));
        verify(dots[0].x > graph.edge(3) && dots[0].x < graph.edge(4));
        verify(dots[1].y + dots[1].height < graph.ground - graph.columnHeight(8));
        compare(one(section, "heading").text, "≥$30.00 estimated");
        graph.markIndex(3);
        verify(one(section, "heading").text.endsWith(" · no price"));
        graph.markIndex(8);
        verify(one(section, "heading").text.endsWith(" · ≥$2.00 estimated"));
    }

    function test_groups_are_named() {
        const section = make(makeHistory("2022-01-15", 1826, varied), { period: "all" });
        compare(one(section, "step").text, "each step is 7 days");
        graphOf(section).markIndex(259);
        verify(one(section, "heading").text.startsWith("1 – 7 Jan 2027 · "), one(section, "heading").text);
        section.width = 200;
        settle(section);
        compare(one(section, "step").text, "each step is a month");
        section.width = 468;
        section.period = "365d";
        settle(section);
        compare(one(section, "step").text, "");
        compare(one(section, "from").text, "15 Jan 2026");
        compare(one(section, "to").text, "14 Jan 2027");
    }

    function test_without_history() {
        const section = make(null);
        const message = () => {
            verify(!shown(section, "heading") && !shown(section, "choice-30d") && !shown(section, "scale"));
            return one(section, "message").text;
        };
        compare(message(), "The history is not known.");
        section.backend.historyLoaded = false;
        compare(message(), "Loading the history…");
        section.backend.failures = { history: {} };
        compare(message(), "The history is not known.");
        section.backend.running = ["scan"];
        compare(message(), "Reading Claude Code's logs…");
        section.backend.history = makeHistory("", 0, () => 0);
        compare(message(), "Reading Claude Code's logs…");
        section.backend.running = [];
        compare(message(), "No use of Claude Code found on this computer yet.");
        // A later scan does not hide what is known.
        section.backend.history = makeHistory("2026-12-16", 30, varied);
        section.backend.running = ["scan"];
        verify(!shown(section, "message") && shown(section, "heading"));
    }

    function test_loading_keeps_the_place() {
        const section = make(null);
        section.backend.historyLoaded = false;
        section.backend.running = ["scan", "history"];
        section.backend.reply = { usage_today: {}, problems: [] };
        compare(one(section, "message").text, "Loading the history…");  // not "reading logs": they were read before
        settle(section);
        const before = section.implicitHeight;
        section.backend.history = makeHistory("2025-12-11", 400, varied);
        settle(section);
        compare(section.implicitHeight, before);
        section.backend.history = null;
        section.backend.reply = { usage_today: null, problems: [] };
        compare(one(section, "message").text, "Reading Claude Code's logs…");
        settle(section);
        verify(section.implicitHeight < 40);
    }

    function test_nothing_is_cut_off() {
        for (const width of [360, 468]) {
            const section = make(makeHistory("2025-12-11", 400, i => [123456789 + i, 1234, 5]), { width: width, period: "365d" });
            graphOf(section).markIndex(300);
            for (const name of ["heading", "scale", "from", "to", "choice-30d", "choice-cost"]) {
                const item = one(section, name);
                const right = item.mapToItem(section, item.width, 0).x;
                verify(right <= width && (item.contentWidth || 0) <= item.width + 1, name + " at " + width + ": " + right);
                verify(!item.truncated);
            }
        }
    }

    function test_long_words_wrap() {
        const history = makeHistory("2026-06-29", 200, i => [123456789, 1481.1, 5]);
        const section = make(history, { period: "365d", unit: "cost" });
        const beside = section.implicitHeight;
        section.width = 240;
        settle(section);
        const starts = one(section, "starts");
        compare(starts.text, "history starts 29 Jun 2026");
        verify(starts.y >= one(section, "heading").y + one(section, "heading").contentHeight - 8);
        verify(starts.contentWidth <= starts.width && !starts.truncated);
        const height = section.implicitHeight;
        verify(height > beside);
        graphOf(section).markIndex(300);
        settle(section);
        compare(section.implicitHeight, height);  // nothing jumps while a day is marked
        section.width = 150;
        settle(section);
        const key = one(section, "dotKey");
        verify(key.width <= 150, key.width);
        verify(key.height > 20);  // on two lines
    }

    function test_dots_of_narrow_steps_stand_in_one_row() {
        const section = make(makeHistory("2026-01-15", 365, i => [1000 + i, 1 + i % 9, i % 2]), { period: "365d", unit: "cost" });
        const graph = graphOf(section);
        const dots = all(section, "dot");
        verify(dots.length > 180);
        verify(dots.every(dot => dot.y > graph.ground && dot.y + dot.height === graph.height));
        section.period = "30d";
        settle(section);
        verify(all(section, "dot").every(dot => dot.y < graph.ground));
    }

    Component {
        id: scopeMaker
        FocusScope {}
    }

    // Closing the drop-down takes the active focus away, and opening gives it back.
    function test_no_focus_lines_after_a_click_and_reopening() {
        const section = make(makeHistory("2025-12-11", 400, varied));
        const scope = createTemporaryObject(scopeMaker, test), other = createTemporaryObject(scopeMaker, test);
        section.parent = scope;
        const graph = graphOf(section);
        for (const [item, part] of [[graph, graph], [one(section, "choice-90d"), one(section, "choice-90d").parent]]) {
            mouseClick(item);
            other.forceActiveFocus();
            verify(!part.activeFocus);
            scope.forceActiveFocus();
            verify(part.activeFocus && !part.keyboard);
        }
        keyClick(Qt.Key_Tab);
        keyClick(Qt.Key_Tab);
        verify(graph.keyboard);  // the click before does not count any more
    }

    function test_five_years_are_quick() {
        const history = makeHistory("2022-01-15", 1826, varied);
        const section = make(history, { width: 900, period: "30d" });
        const started = Date.now();
        section.period = "all";
        section.unit = "cost";
        section.period = "365d";
        waitForItemPolished(section);
        const took = Date.now() - started;
        verify(took < 500, took + " ms");
    }
}
