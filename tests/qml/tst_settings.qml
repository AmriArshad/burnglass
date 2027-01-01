// The settings page as Plasma uses it: values go in and come out as cfg_ properties.
import QtQuick
import QtTest
import org.kde.kirigami as Kirigami
import "../../package/contents/ui/config"
import "../../package/contents/ui/shared"

TestCase {
    id: test
    name: "Settings"
    when: windowShown
    visible: true
    width: 700
    height: 700

    // Plasma gives these to widgets only.
    function i18n(text, ...values) {
        return values.reduce((all, value, i) => all.replace("%" + (i + 1), value), text);
    }
    function i18nc(context, text, ...values) {
        return i18n(text, ...values);
    }
    function i18np(one, many, ...values) {
        return i18n(values[0] === 1 ? one : many, ...values);
    }

    Component {
        id: pageMaker
        ConfigGeneral {
            anchors.fill: parent
            cfg_limitMinutes: 5
            cfg_panelSession: true
            cfg_panelWeek: true
            cfg_panelTokens: true
            cfg_panelHourglass: true
        }
    }
    // Notes what would run, and answers only when the test says so.
    Component {
        id: standIn
        Backend {
            property var log: []
            automatic: false
            function execute(command, words) {
                log.push(words.slice(2));
            }
        }
    }

    function make(more) {
        const page = createTemporaryObject(pageMaker, test, more || {});
        verify(page);
        page.backend = standIn.createObject(page);
        waitForRendering(page);
        return page;
    }

    function part(page, name) {
        const found = findChild(page, name);
        verify(found, name);
        return found;
    }

    function press(page, name) {
        if (name === "import") {
            tryVerify(() => part(page, name).enabled);
        }
        mouseClick(part(page, name));
    }

    function answer(page, change) {
        page.backend.finish("import-t3", 0, JSON.stringify(Object.assign({ contract: 1, sample: null,
            generated_at: 1000, limits: { meters: [] }, problems: [], command_problems: [] }, change)));
    }

    function problem(code, message) {
        return { source: "import", code: code, message: message };
    }

    function test_panel_boxes_data() {
        return [
            { tag: "session", key: "cfg_panelSession" }, { tag: "week", key: "cfg_panelWeek" },
            { tag: "tokens", key: "cfg_panelTokens" }, { tag: "hourglass", key: "cfg_panelHourglass" }
        ];
    }

    function test_panel_boxes(data) {
        const page = make();
        press(page, data.tag);
        for (const other of test_panel_boxes_data()) {
            compare(page[other.key], other.key !== data.key, other.key);
        }
        compare(part(make({ [data.key]: false }), data.tag).checked, false);
    }

    function test_the_last_box_stays() {
        const page = make({ cfg_panelSession: false, cfg_panelTokens: false });
        press(page, "week");
        verify(!page.cfg_panelWeek);
        press(page, "hourglass");
        verify(page.cfg_panelHourglass);
        press(page, "session");
        press(page, "hourglass");
        verify(!page.cfg_panelHourglass);
        press(page, "session");
        verify(page.cfg_panelSession);
    }

    function test_everything_off_in_the_file() {
        const page = make({ cfg_panelSession: false, cfg_panelWeek: false, cfg_panelTokens: false, cfg_panelHourglass: false });
        verify(part(page, "hourglass").checked);  // as the panel shows it
        verify(!page.cfg_panelSession && !page.cfg_panelWeek && !page.cfg_panelTokens);
    }

    function test_interval() {
        const page = make({ cfg_limitMinutes: 30 });
        const box = part(page, "interval");
        compare(box.displayText, "30 minutes");
        compare(box.currentText, "30 minutes");
        box.activated(0);
        compare(page.cfg_limitMinutes, 5);
        verify(box.choices.every(minutes => minutes >= 5));
        box.activated(box.choices.length - 1);
        compare(page.cfg_limitMinutes, 60);
        compare(box.displayText, "1 hour");
        page.cfg_limitMinutes = 7;  // from the settings file
        compare(box.displayText, "7 minutes");
    }

    function test_import_and_its_result() {
        const page = make();
        const message = part(page, "outcome");
        verify(!message.visible);
        verify(!part(page, "importing").visible);
        press(page, "import");
        compare(page.backend.log, [["import-t3", "--interval", "300"]]);
        verify(part(page, "importing").visible);
        verify(!part(page, "import").enabled);
        mouseClick(part(page, "import"));
        compare(page.backend.log.length, 1);

        answer(page, { import: { days_added: 12, first_day: "2026-11-23", last_day: "2026-12-31" } });
        verify(!part(page, "importing").visible);
        verify(message.visible);
        compare(message.type, Kirigami.MessageType.Positive);
        compare(message.text, "12 days added. The file covers 23 Nov 2026 to 31 Dec 2026.");

        // Dismissed, and there again after the next one
        message.visible = false;
        press(page, "import");
        verify(!message.visible);
        answer(page, { import: { days_added: 0, first_day: "2026-12-31", last_day: "2026-12-31" } });
        verify(message.visible);
        compare(message.type, Kirigami.MessageType.Positive);
        compare(message.text, "Nothing new: the history already has this import (31 Dec 2026).");
    }

    function test_double_click_imports_once() {
        const page = make();
        press(page, "import");
        answer(page, { import: { days_added: 12, first_day: "2026-11-23", last_day: "2026-12-31" } });
        mouseClick(part(page, "import"));  // the second click, after a very short import
        compare(page.backend.log.length, 1);
        verify(part(page, "outcome").text.startsWith("12 days added."));
        press(page, "import");  // a moment later it works again
        compare(page.backend.log.length, 2);
    }

    function test_import_with_replies_left_out() {
        const page = make();
        const left = [problem("bad_date", "Some are left out.")];
        press(page, "import");
        answer(page, { import: { days_added: 1, first_day: "2026-12-30", last_day: "2026-12-31" }, command_problems: left });
        compare(part(page, "outcome").type, Kirigami.MessageType.Warning);
        compare(part(page, "outcome").text, "1 day added. The file covers 30 Dec 2026 to 31 Dec 2026. Some are left out.");
        press(page, "import");
        answer(page, { import: { days_added: 0, first_day: null, last_day: null }, command_problems: left });
        compare(part(page, "outcome").text, "No days were added. Some are left out.");
    }

    function test_import_that_fails() {
        const page = make();
        const message = part(page, "outcome");
        press(page, "import");
        answer(page, { import: { days_added: 1, first_day: "2026-12-30", last_day: "2026-12-31" } });
        press(page, "import");
        verify(!message.visible);  // it is about the one before
        answer(page, { import: null, command_problems: [problem("import_damaged", "The file is damaged.")] });
        verify(message.visible);
        compare(message.type, Kirigami.MessageType.Error);
        compare(message.text, "The file is damaged.");
        press(page, "import");
        answer(page, { import: { days_added: 1, first_day: "2026-12-30", last_day: "2026-12-31" } });
        press(page, "import");
        page.backend.finish("import-t3", 127, "");  // the script itself did not run
        compare(message.type, Kirigami.MessageType.Error);
        compare(message.text, "Python 3 was not found.");
    }

    function test_path_of_the_chosen_file() {
        const page = make();
        compare(page.pathOf("file:///home/user/it's%20100%25%20%231/a.json"), "/home/user/it's 100% #1/a.json");
    }

    function test_sample_data_cannot_import() {
        verify(!part(make({ cfg_sampleState: "normal" }), "import").enabled);
    }

    // With its own backend: it finds the script, and starts nothing that the user did not ask for.
    function test_real_script() {
        const page = createTemporaryObject(pageMaker, test);
        wait(100);
        compare(page.backend.running, []);
        compare(page.backend.lastRun, {});
        page.backend.importT3("/nowhere/usage-scan-cache-v23.json");
        tryVerify(() => part(page, "outcome").visible, 10000);
        compare(part(page, "outcome").text, "No saved usage from T3 Code was found.");
        compare(Object.keys(page.backend.lastRun), ["import-t3"]);
    }
}
