// Numbers on a German computer. Run by run.sh on its own, with that locale.
import QtTest
import "../../package/contents/ui/shared"

TestCase {
    name: "German"

    function test_one_notation_for_all_numbers() {
        // Without this the rest would prove nothing.
        compare(Number(1234567).toLocaleString(Qt.locale(), "f", 0), "1.234.567");
        compare(Format.exact(7597), "7,597");
        compare(Format.tokens(5.7e6), "5.7M");
        compare(Format.cost({ usd: 1001.7, partial: true }), "≥$1,001");
        compare(Format.cost({ usd: 12.3, partial: false }), "$12.30");
    }
}
