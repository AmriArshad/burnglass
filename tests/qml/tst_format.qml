import QtQuick
import QtTest
import "../../package/contents/ui/shared"

TestCase {
    name: "Format"

    function test_tokens() {
        const want = {0: "0", 999: "999", 1000: "1.0K", 12345: "12.3K", 99950: "100K", 999499: "999K",
            999500: "1.0M", 29928463: "29.9M", 616000000: "616M", 1234000000: "1.2B"};
        for (const count in want) {
            compare(Format.tokens(Number(count)), want[count]);
        }
    }

    function test_exact() {
        compare(Format.exact(1234567, Qt.locale("en_US")), "1,234,567");
        compare(Format.exact(1234567, Qt.locale("C")), "1,234,567");
    }

    function test_cost() {
        const cost = (usd, partial) => Format.cost({usd: usd, partial: partial});
        compare(cost(null, true), "no price");
        compare(cost(0, false), "$0.00");
        compare(cost(0.004, false), "<$0.01");
        compare(cost(12.345, false), "$12.35");
        compare(cost(12, true), "≥$12.00");
        compare(cost(0.004, true), "≥$0.00");  // not "less than": the real cost may be high
        compare(cost(12.349, true), "≥$12.34");
        compare(cost(0.29, true), "≥$0.29");
        compare(cost(1999.9, true), "≥$1,999");
        compare(cost(1234.5, false), "$1,235");
        compare(Format.money(3290.76), "$3,291");
        compare(Format.money(-2.5), "\u2212$2.50");
    }

    function test_clock_and_date() {
        const at = (day, hour) => new Date(2027, 0, day, hour).getTime() / 1000;
        const time = seconds => new Date(seconds * 1000).toLocaleTimeString(Qt.locale(), Locale.ShortFormat);
        const named = (seconds, format) => new Date(seconds * 1000).toLocaleDateString(Qt.locale(), format) + " " + time(seconds);
        const now = at(14, 23);
        compare(Format.clock(at(14, 1), now), time(at(14, 1)));
        compare(Format.clock(at(15, 1), now), named(at(15, 1), "ddd"));
        compare(Format.clock(at(20, 1), now), named(at(20, 1), "ddd"));
        // The same weekday as today would be misleading.
        compare(Format.clock(at(21, 1), now), named(at(21, 1), "d MMM"));
        compare(Format.date("2027-01-02"), new Date(2027, 0, 2).toLocaleDateString(Qt.locale(), "d MMM yyyy"));
    }

    function test_percent() {
        compare(Format.percent(41.6), "42%");
        compare(Format.percent(99.7), "99%");
        compare(Format.percent(100), "100%");
    }

    function test_times() {
        compare(Format.duration(5), "1m");
        compare(Format.duration(3599), "1h");
        compare(Format.duration(7980), "2h 13m");
        compare(Format.duration(277200), "3d 5h");
        compare(Format.age(null, 100), "not read yet");
        compare(Format.age(100, 130), "read just now");
        compare(Format.age(100, 220), "read 2m ago");
        compare(Format.age(9000, 100), "read at an unknown time");
    }

    function test_stale_and_reset() {
        verify(!Format.isStale({stale_at: null}, 5));
        verify(!Format.isStale({stale_at: 100}, 99));
        verify(Format.isStale({stale_at: 100}, 100));
        compare(Format.resets({resets_at: 100}, 100), "has reset since");
        compare(Format.resets({resets_at: 700}, 100), "resets in 10m");
        compare(Format.resets({resets_at: null}, 100), "");
    }
}
