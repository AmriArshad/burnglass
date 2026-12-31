// Totals in the drop-down (feature 7). Stub.
import "../shared"

SectionStub {
    required property Backend backend
    readonly property var history: backend.history

    title: i18n("Totals")
    detail: history ? i18n("%1 in the last 30 days", Format.tokens(history.periods["30d"].tokens.total)) : backend.historyLoaded ? i18n("Not known") : i18n("Loading")
}
