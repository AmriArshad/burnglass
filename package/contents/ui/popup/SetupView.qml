// First run and sign-in (feature 9). Stub: names the state, offers nothing yet.
import "../shared"

SectionStub {
    required property Backend backend
    readonly property string setup: backend.reply ? backend.reply.setup : ""

    title: i18n("Setup")
    detail: ({
        first_run: i18n("Nothing has been read yet."),
        claude_missing: i18n("Claude Code was not found on this computer."),
        signed_out: i18n("Claude Code is not signed in.")
    })[setup] || ""
}
