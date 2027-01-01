// The way from a new install to the first reading: what the user sees and can press.
import QtQuick
import QtQuick.Window
import QtTest
import "../../package/contents/ui/shared"
import "../../package/contents/ui/popup"

TestCase {
    id: test
    name: "Setup"
    when: windowShown
    visible: true  // or no part of the view counts as visible
    width: 700
    height: 500

    // Plasma gives this to widgets only.
    function i18n(text, ...values) {
        return values.reduce((all, value, i) => all.replace("%" + (i + 1), value), text);
    }

    // Notes what would run, and answers only when the test says so.
    Component {
        id: sceneMaker
        Item {
            id: scene
            property alias backend: fake
            property alias view: setup
            property var pages: []
            width: 440
            height: 400
            Backend {
                id: fake
                property var log: []
                function execute(command, words) {
                    log.push(words.slice(2).filter(w => !["--interval", "300"].includes(w)).join(" "));
                }
                function runDue() {}
            }
            SetupView {
                id: setup
                width: parent.width
                height: implicitHeight
                backend: fake
                openPage: url => scene.pages.push(url)
            }
        }
    }
    Component {
        id: windowMaker
        Window {
            width: 500
            height: 400
        }
    }
    TextEdit {
        id: clipboard
        y: 450
    }

    readonly property var meter: ({ kind: "session", label: "5-hour limit", percent: 42, level: "normal", resets_at: null })

    function answer(setup, code, limits, more) {
        return JSON.stringify(Object.assign({
            contract: 1, sample: null, generated_at: 1000, setup: setup, command_problems: [],
            problems: code ? [{ source: "limits", code: code, message: "Message of " + code + "." }] : [],
            claude: { installed: true, signed_in: setup === "signed_out" ? false : code === "claude_failed" ? null : true },
            limits: Object.assign({ status: code ? "failed" : "ok", read_at: null, next_try_at: null, meters: [] }, limits)
        }, more));
    }

    function make(...first) {
        const scene = createTemporaryObject(sceneMaker, test);
        scene.backend.finish("snapshot", 0, answer(...first));
        compare(scene.backend.running, []);
        scene.backend.log = [];
        return scene;
    }

    function signInEnds(scene, result) {
        scene.backend.finish("sign-in", 0, answer("signed_out", "signed_out", {},
            { sign_in: { result: result, command: "~/.local/bin/claude auth login" } }));
    }

    // What is really on the screen
    function part(scene, name) {
        const item = findChild(scene.view, name);
        verify(item, name);
        return item;
    }
    function textOf(scene, name) {
        const item = part(scene, name);
        return item.visible ? item.text : "";
    }
    function press(scene, name) {
        const item = part(scene, name);
        verify(item.visible, name + " cannot be seen");
        wait(20);  // the layout follows one frame later
        mouseClick(item);
    }

    function test_says_what_is_missing_data() {
        return [
            { tag: "missing", state: ["claude_missing", "claude_missing"], title: "Claude Code not found",
                main: "How to install it", again: "Check again", step: 0 },
            { tag: "old", state: ["first_run", "claude_old"], title: "Claude Code is too old",
                main: "How to update it", again: "Check again", step: 0 },
            { tag: "old, with history", state: ["ready", "claude_old"], title: "Claude Code is too old",
                main: "How to update it", again: "Check again", step: 0 },
            { tag: "signed out", state: ["signed_out", "signed_out"], title: "Not signed in",
                main: "Sign in", again: "Check again", step: 1 },
            { tag: "nothing read", state: ["first_run", "", { status: "none" }], title: "Reading your limits…",
                main: "", again: "", step: 2 },
            { tag: "no answer", state: ["first_run", "claude_timeout"], title: "No reading yet",
                main: "Try again", again: "", step: 2, text: "Message of claude_timeout." },
            { tag: "no answer, sign-in not known", state: ["first_run", "claude_failed"], title: "No reading yet",
                main: "Try again", again: "", step: -1, text: "Message of claude_failed." },
            { tag: "no plan", state: ["first_run", "", { status: "no_plan" }], title: "No plan limits",
                main: "", again: "", step: -1, text: "tokens are still counted" }
        ];
    }

    function test_says_what_is_missing(data) {
        const scene = make(...data.state);
        verify(scene.view.needed);
        verify(scene.view.explains);
        compare(textOf(scene, "title"), data.title);
        compare(textOf(scene, "main"), data.main);
        compare(textOf(scene, "again"), data.again);
        compare(textOf(scene, "command"), "");
        compare(textOf(scene, "copy"), "");
        verify(textOf(scene, "text").includes(data.text || ""));
        compare(part(scene, "steps").visible, data.step >= 0);
        for (let i = 0; i < 3 && data.step >= 0; i++) {
            const block = part(scene, "block" + i);
            compare(block.border.width > 0, i === data.step);
            compare(Qt.colorEqual(block.color, Mocha.accent), i < data.step);
        }
    }

    function test_says_nothing_when_all_is_well_data() {
        return [
            { tag: "a reading", state: ["ready", "", { meters: [meter] }] },
            { tag: "a failed reading", state: ["ready", "claude_timeout", { meters: [meter] }] },
            { tag: "no plan, with history", state: ["ready", "", { status: "no_plan" }] }
        ];
    }

    function test_says_nothing_when_all_is_well(data) {
        const view = make(...data.state).view;
        verify(!view.needed);
        verify(!view.explains);
    }

    function test_opens_the_official_pages() {
        const missing = make("claude_missing", "claude_missing");
        press(missing, "main");
        const old = make("first_run", "claude_old");
        press(old, "main");
        compare(missing.pages.concat(old.pages), ["https://code.claude.com/docs/en/setup#install-claude-code",
            "https://code.claude.com/docs/en/setup#update-claude-code"]);
        compare(missing.backend.log, []);
    }

    function test_check_again_shows_that_it_did() {
        const scene = make("claude_missing", "claude_missing");
        const before = textOf(scene, "text");
        wait(20);
        const place = part(scene, "again").mapToItem(scene.view, 0, 0).y;
        press(scene, "again");
        compare(scene.backend.log, ["limits --force"]);
        compare(textOf(scene, "again"), "Checking…");
        press(scene, "again");
        compare(scene.backend.log.length, 1);
        scene.backend.finish("limits", 0, answer("claude_missing", "claude_missing"));
        compare(scene.backend.running, []);  // the second press did nothing
        compare(textOf(scene, "again"), "Check again");
        verify(textOf(scene, "text") !== before);
        wait(20);
        compare(part(scene, "again").mapToItem(scene.view, 0, 0).y, place);

        press(scene, "again");
        scene.backend.finish("limits", 0, answer("signed_out", "signed_out"));
        compare(textOf(scene, "title"), "Not signed in");
        verify(!textOf(scene, "text").includes("still"));
    }

    function test_sign_in_once_and_the_rest_follows() {
        const scene = make("signed_out", "signed_out");
        press(scene, "main");
        compare(scene.backend.log, ["sign-in"]);
        compare(textOf(scene, "title"), "Finish in the terminal");
        compare(textOf(scene, "main"), "");  // a second window helps nobody
        scene.backend.signIn();
        compare(scene.backend.log, ["sign-in"]);

        signInEnds(scene, "done");
        compare(scene.backend.log, ["sign-in", "limits --force"]);
        compare(textOf(scene, "title"), "Signed in");
        verify(textOf(scene, "text").startsWith("Reading your limits"));
        compare(part(scene, "block2").border.width, 2);

        scene.backend.finish("limits", 0, answer("ready", "", { meters: [meter] }));
        compare(scene.backend.log.length, 2);  // once
        verify(scene.view.needed);
        verify(!scene.view.explains);
        compare(textOf(scene, "title"), "Signed in");
        verify(!part(scene, "steps").visible);

        // Opening the drop-down reads again. That is no news.
        wait(20);
        scene.backend.opened();
        compare(textOf(scene, "title"), "Signed in");
        verify(textOf(scene, "text").startsWith("That was all"));
        for (const command of scene.backend.running) {
            scene.backend.finish(command, 0, answer("ready", "", { meters: [meter] }));
        }
        wait(20);
        verify(textOf(scene, "text").startsWith("That was all"));

        // Signed out much later: a new story
        scene.backend.finish("limits", 0, answer("signed_out", "signed_out", { meters: [meter] }));
        tryVerify(() => scene.backend.signInResult === null);
        verify(textOf(scene, "text").startsWith("Sign in once"));
    }

    function test_a_sign_in_that_did_not_work_data() {
        return [
            { tag: "failed", result: "failed", code: "signed_out", title: "Not signed in",
                text: "did not finish", main: "Sign in" },
            { tag: "ended, still signed out", result: "done", code: "signed_out", title: "Not signed in",
                text: "still says", main: "Sign in" },
            { tag: "worked, no answer", result: "done", code: "claude_timeout", title: "No reading yet",
                text: "The sign-in worked. Message of claude_timeout.", main: "Try again" }
        ];
    }

    function test_a_sign_in_that_did_not_work(data) {
        const scene = make("signed_out", "signed_out");
        press(scene, "main");
        signInEnds(scene, data.result);
        scene.backend.finish("limits", 0, answer("signed_out", data.code));
        compare(textOf(scene, "title"), data.title);
        verify(textOf(scene, "text").includes(data.text), textOf(scene, "text"));
        compare(textOf(scene, "main"), data.main);  // it was gone in between
        scene.backend.log = [];
        press(scene, "main");
        compare(scene.backend.log, [data.main === "Sign in" ? "sign-in" : "limits --force"]);
    }

    // Nobody asked Claude Code, so the view must not say what it "says".
    function test_a_window_that_is_still_open() {
        const scene = make("signed_out", "signed_out", {}, { sign_in_open: true });
        compare(textOf(scene, "title"), "Not signed in");
        compare(textOf(scene, "text"), "A sign-in window is still open. Finish there, or open a new one.");
        compare(textOf(scene, "main"), "Sign in");
        scene.backend.opened();
        scene.backend.finish("limits", 0, answer("signed_out", "signed_out", {}, { sign_in_open: true }));
        verify(textOf(scene, "text").startsWith("A sign-in window is still open."));
        // Now somebody asks.
        press(scene, "again");
        scene.backend.finish("limits", 0, answer("signed_out", "signed_out", {}, { sign_in_open: true }));
        compare(textOf(scene, "text"), "Claude Code still says that nobody is signed in.");
    }

    function test_check_again_beside_our_own_window() {
        const scene = make("signed_out", "signed_out");
        press(scene, "main");
        press(scene, "again");
        compare(scene.backend.log, ["sign-in", "limits --force"]);
        scene.backend.finish("limits", 0, answer("signed_out", "signed_out", {}, { sign_in_open: true }));
        compare(textOf(scene, "title"), "Finish in the terminal");
        verify(textOf(scene, "text").startsWith("Claude Code still says"));
        // Signed in somewhere else, and the window is forgotten
        press(scene, "again");
        scene.backend.finish("limits", 0, answer("ready", "", { meters: [meter] }, { sign_in_open: true }));
        verify(!scene.view.needed);
    }

    function test_a_check_without_an_answer_claims_none_data() {
        return [
            { tag: "timeout", text: "claude_timeout", finish: b => b.finish("limits", 0, answer("signed_out", "claude_timeout")) },
            { tag: "crash", text: "could not run", finish: b => b.finish("limits", 1, "") }
        ];
    }

    function test_a_check_without_an_answer_claims_none(data) {
        for (const start of ["signed_out", "no_terminal", "signing_in"]) {
            const scene = make("signed_out", "signed_out");
            if (start !== "signed_out") {
                press(scene, "main");
            }
            if (start === "no_terminal") {
                signInEnds(scene, "no_terminal");
            }
            compare(scene.view.phase, start);
            press(scene, "again");
            data.finish(scene.backend);
            verify(!textOf(scene, "text").includes("still says"), start + ": " + textOf(scene, "text"));
            if (start === "signed_out" && data.tag === "timeout") {
                verify(textOf(scene, "text").startsWith("Message of claude_timeout."));
            }
        }
    }

    function test_no_terminal() {
        const scene = make("signed_out", "signed_out");
        press(scene, "main");
        signInEnds(scene, "no_terminal");
        compare(scene.backend.log, ["sign-in"]);  // nothing changed, so nothing to ask
        compare(textOf(scene, "title"), "No terminal opened");
        compare(textOf(scene, "command"), "~/.local/bin/claude auth login");
        press(scene, "copy");
        compare(textOf(scene, "copy"), "Copied");
        clipboard.text = "";
        clipboard.paste();
        compare(clipboard.text, "~/.local/bin/claude auth login");
        // A check that changes nothing says so, and leaves the button where it was.
        const before = textOf(scene, "text");
        const place = part(scene, "again").mapToItem(scene.view, 0, 0).y;
        press(scene, "again");
        compare(scene.backend.log, ["sign-in", "limits --force"]);
        compare(textOf(scene, "again"), "Checking…");
        scene.backend.finish("limits", 0, answer("signed_out", "signed_out"));
        compare(textOf(scene, "title"), "No terminal opened");
        verify(textOf(scene, "text") !== before);
        wait(20);
        compare(part(scene, "again").mapToItem(scene.view, 0, 0).y, place);
        // And there is a way back.
        compare(textOf(scene, "main"), "Sign in");
        press(scene, "main");
        compare(scene.backend.log.slice(2), ["sign-in"]);
        compare(textOf(scene, "title"), "Finish in the terminal");
    }

    function test_our_own_script_crashed() {
        const scene = make("signed_out", "signed_out");
        press(scene, "main");
        scene.backend.finish("sign-in", 0, "");
        compare(textOf(scene, "title"), "The sign-in did not start");
        compare(textOf(scene, "command"), "claude auth login");
        compare(textOf(scene, "main"), "Sign in");
    }

    function test_one_hourglass() {
        const scene = make("signed_out", "signed_out");
        const glass = Array.from(scene.view.children).find(c => c instanceof Hourglass);
        verify(glass.visible);
        verify(part(scene, "title").mapToItem(scene.view, 0, 0).x > glass.width);
        scene.backend.finish("limits", 0, answer("signed_out", "signed_out", { meters: [meter] }));
        verify(!glass.visible);
        verify(!part(scene, "steps").visible);
        wait(20);
        compare(part(scene, "title").mapToItem(scene.view, 0, 0).x, 0);
    }

    function test_fits_data() {
        return [{ tag: "22 units", width: 360 }, { tag: "28 units", width: 468 }];
    }

    function test_fits(data) {
        const scene = make("signed_out", "signed_out");
        scene.width = data.width;
        signInEnds(scene, "no_terminal");
        wait(20);
        for (const name of ["title", "text", "command", "main", "copy", "steps"]) {
            const item = part(scene, name);
            verify(item.visible, name);
            const room = name === "copy" ? item.padding : 0;  // its empty edge may stand out, its word may not
            const corner = item.mapToItem(scene.view, item.width - room, item.height);
            verify(corner.x <= scene.view.width, name + " is too wide");
            verify(corner.y <= scene.view.height, name + " is too low");
            verify(item.width >= Math.floor(Math.min(item.implicitWidth, scene.view.width / 2)), name + " is cut");
        }
    }

    function test_news_is_told_once() {
        const scene = make("signed_out", "signed_out");
        const window = createTemporaryObject(windowMaker, test, { visible: true });
        scene.parent = window.contentItem;
        scene.backend.signIn();
        window.visible = false;  // the terminal came to the front
        signInEnds(scene, "done");
        scene.backend.finish("limits", 0, answer("ready", "", { meters: [meter] }));
        window.visible = true;
        compare(scene.view.phase, "welcome");
        window.visible = false;
        verify(!scene.view.needed);

        scene.backend.finish("limits", 0, answer("signed_out", "signed_out"));
        signInEnds(scene, "no_terminal");
        window.visible = true;
        window.visible = false;
        compare(scene.view.phase, "no_terminal");  // the user may still need the command
    }
}
