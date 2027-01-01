// History in the drop-down (feature 8). Stub.
import "../shared"

SectionStub {
    required property Backend backend
    property string period: "30d"
    property string unit: "tokens"
    readonly property var history: backend.history

    title: i18n("History")
    detail: history ? i18np("%1 day of history", "%1 days of history", history.days.length) : backend.historyLoaded ? i18n("Not known") : i18n("Loading")
}
