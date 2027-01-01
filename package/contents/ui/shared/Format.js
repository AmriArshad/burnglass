// Turns contract values into words. Pure functions: pass the time in, never read a clock here.
.pragma library

// 950, 12.3K, 4.6M, 1.2B
function tokens(count) {
    const units = [[1e9, "B"], [1e6, "M"], [1e3, "K"]];
    for (let i = 0; i < units.length; i++) {
        const size = units[i][0];
        // From 999.5K on, the shorter form of the next unit is 1.0M, not 1000K.
        if (count >= size * 0.9995) {
            const value = count / size;
            return (value >= 99.95 ? Math.round(value).toString() : value.toFixed(1)) + units[i][1];
        }
    }
    return Math.round(count).toString();
}

// 1,234,567 in the user's own locale. The "C" locale of a system without one has no separators.
function exact(count, locale) {
    const own = locale || Qt.locale();
    return Number(count).toLocaleString(own.name === "C" ? Qt.locale("en_US") : own, "f", 0);
}

// A cost object from the contract. A partial cost is a lower bound, so it is rounded down.
function cost(value) {
    if (value.usd === null) {
        return "no price";
    }
    if (value.partial) {
        const cents = Math.floor(value.usd * 100 + 1e-6) / 100;
        return "≥$" + (cents >= 1000 ? exact(Math.floor(cents), Qt.locale("en_US")) : cents.toFixed(2));
    }
    const amount = value.usd >= 1000 ? exact(value.usd, Qt.locale("en_US"))
        : value.usd > 0 && value.usd < 0.01 ? "0.01" : value.usd.toFixed(2);
    return (value.usd > 0 && value.usd < 0.01 ? "<$" : "$") + amount;
}

// An amount that can be below zero, such as what the cache saved.
function money(usd) {
    return (usd < 0 ? "\u2212" : "") + cost({ usd: Math.abs(usd), partial: false });
}

// Never rounds up to 100%: a limit that is not reached must not look reached.
function percent(value) {
    return (value > 99 && value < 100 ? 99 : Math.round(value)) + "%";
}

// 45 s -> "1m", 2 h 13 min -> "2h 13m", 3 days 5 h -> "3d 5h"
function duration(seconds) {
    const minutes = Math.max(1, Math.round(seconds / 60));
    if (minutes < 60) {
        return minutes + "m";
    }
    const hours = Math.floor(minutes / 60);
    if (hours < 24) {
        return hours + "h" + (minutes % 60 ? " " + minutes % 60 + "m" : "");
    }
    return Math.floor(hours / 24) + "d" + (hours % 24 ? " " + hours % 24 + "h" : "");
}

// "14:13", "Sun 17:00" or "24 Jan 17:00", in the user's own format
function clock(seconds, now) {
    const date = new Date(seconds * 1000);
    const today = new Date(now * 1000);
    const time = date.toLocaleTimeString(Qt.locale(), 1);  // Locale.ShortFormat, which is unknown in a library
    if (date.toDateString() === today.toDateString()) {
        return time;
    }
    // A week from now has the same weekday as today.
    const days = Math.round((new Date(date).setHours(12, 0, 0, 0) - new Date(today).setHours(12, 0, 0, 0)) / 864e5);
    return date.toLocaleDateString(Qt.locale(), days > 0 && days < 7 ? "ddd" : "d MMM") + " " + time;
}

// "2027-01-14" -> "14 Jan 2027"
function date(day, format) {
    const [year, month, number] = day.split("-").map(Number);
    return new Date(year, month - 1, number).toLocaleDateString(Qt.locale(), format || "d MMM yyyy");
}

function age(readAt, now) {
    if (readAt === null) {
        return "not read yet";
    }
    if (readAt - now > 60) {
        return "read at an unknown time";  // the clock was set back
    }
    return now - readAt < 60 ? "read just now" : "read " + duration(now - readAt) + " ago";
}

function isStale(limits, now) {
    return limits.stale_at !== null && now >= limits.stale_at;
}

// The window has started again since this reading, so its percent is about the past.
function hasReset(meter, now) {
    return meter.resets_at !== null && now >= meter.resets_at;
}

function resets(meter, now) {
    if (meter.resets_at === null) {
        return "";
    }
    return hasReset(meter, now) ? "has reset since" : "resets in " + duration(meter.resets_at - now);
}

function meter(limits, kind) {
    return limits.meters.find(m => m.kind === kind) || null;
}
