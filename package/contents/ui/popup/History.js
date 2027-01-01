// The history graph's sums and words. Pure functions, no drawing.
.pragma library
.import "../shared/Format.js" as Format

const DAY = 86400000;
const SHORTEST = 7;  // days on the axis, also when "all time" is less

// Days are counted in UTC, where each one has 24 hours. The day itself was fixed by the script.
function serial(day) {
    const part = day.split("-").map(Number);
    return Date.UTC(part[0], part[1] - 1, part[2]) / DAY;
}

function dayOf(number) {
    return new Date(number * DAY).toISOString().slice(0, 10);
}

// The columns of a period: {from, step, columns: [{from, to, known, tokens, cost}]}, where the
// first `from` is the first day on the axis, known or not.
// One column is one day. When `room` is too small for that, it is 7 days, counted back from the
// last day so that only the oldest column can be short, and after that a calendar month.
// `known` is false for the time before the history starts, which is not the same as no use.
function group(history, period, room) {
    const range = history.periods[period];
    const days = history.days.filter(d => d.day >= range.from && d.day <= range.to);
    const last = serial(range.to);
    const first = period === "all" ? Math.min(serial(range.from), last + 1 - SHORTEST) : serial(range.from);
    const count = last - first + 1;
    const step = count <= room ? "day" : Math.ceil(count / 7) <= room ? "week" : "month";
    const firstKnown = days.length ? serial(days[0].day) : last + 1;

    const columns = [];
    let key = null, column = null;
    for (let at = first; at <= last; at++) {
        const known = at >= firstKnown;
        const day = known ? days[at - firstKnown].day : dayOf(at);
        const next = step === "day" ? at : step === "week" ? Math.floor((last - at) / 7) : day.slice(0, 7);
        if (next !== key) {
            key = next;
            column = { from: day, to: day, known: false, tokens: 0, micros: 0, priced: false, unpriced: 0 };
            columns.push(column);
        }
        column.to = day;
        if (known) {
            const source = days[at - firstKnown];
            if (!column.known) {
                column.known = true;
                column.from = day;
            }
            column.tokens += source.tokens.total;
            column.unpriced += source.cost.unpriced_tokens;
            if (source.cost.usd !== null) {
                // The script gives six decimals, so whole millionths add up without an error.
                column.micros += Math.round(source.cost.usd * 1e6);
                column.priced = column.priced || source.tokens.total > 0;
            }
        }
    }
    return {
        from: dayOf(first),
        step: step,
        columns: columns.map(c => ({
            from: c.from,
            to: c.to,
            known: c.known,
            tokens: c.tokens,
            cost: { usd: c.priced || c.unpriced === 0 ? c.micros / 1e6 : null, partial: c.unpriced > 0 }
        }))
    };
}

// What a column's height stands for, or null when that is not known.
function value(column, unit) {
    return !column.known ? null : unit === "cost" ? column.cost.usd : column.tokens;
}

// The top of the scale: the first round number that no column goes over.
function scaleTop(columns, unit) {
    const most = columns.reduce((max, c) => Math.max(max, value(c, unit) || 0), 0);
    if (most <= 0) {
        return 0;
    }
    const least = unit === "cost" ? 0.01 : 10;
    if (most <= least) {
        return least;
    }
    let power = Math.floor(Math.log10(most));
    for (;; power++) {
        for (const lead of [1, 1.5, 2, 2.5, 3, 4, 5, 6, 8]) {
            const top = Number(lead + "e" + power);
            if (top >= most) {
                return top;
            }
        }
    }
}

// 40M, 1.5K, $20, $0.50, $1,500
function scaleText(top, unit) {
    if (unit === "cost") {
        const digits = Number.isInteger(top) ? 0 : top < 0.1 && Math.round(top * 1000) % 10 ? 3 : 2;
        return "$" + top.toLocaleString(Qt.locale("en_US"), "f", digits);
    }
    return Format.tokens(top).replace(/\.0(?=\D|$)/, "");
}

// Noon, because midnight does not exist on some days that change to summer time.
function dateText(day, format, locale) {
    const part = day.split("-").map(Number);
    return new Date(part[0], part[1] - 1, part[2], 12).toLocaleDateString(locale || Qt.locale(), format);
}

// The name of a column: "Tue 12 Jan", "4 – 10 Jan 2027", "28 Dec 2026 – 3 Jan 2027", "Jan 2027"
function columnText(column, step, withYear, locale) {
    const from = column.from, to = column.to;
    if (step === "day") {
        return dateText(from, withYear ? "ddd d MMM yyyy" : "ddd d MMM", locale);
    }
    const end = dateText(to, "d MMM yyyy", locale);
    if (from === to) {
        return end;
    }
    if (step === "month" && from.endsWith("-01") && dayOf(serial(to) + 1).endsWith("-01")) {
        return dateText(from, "MMM yyyy", locale);
    }
    if (from.slice(0, 7) === to.slice(0, 7)) {
        return Number(from.slice(8)) + " – " + end;
    }
    return dateText(from, from.slice(0, 4) === to.slice(0, 4) ? "d MMM" : "d MMM yyyy", locale) + " – " + end;
}
