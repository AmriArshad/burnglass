// Models in the drop-down (feature 7). Stub.
import "../shared"

SectionStub {
    required property Backend backend
    readonly property var history: backend.history

    title: i18n("Models")
    detail: history ? i18np("%1 model in the last 30 days", "%1 models in the last 30 days", history.periods["30d"].models.length) : backend.historyLoaded ? i18n("Not known") : i18n("Loading")
}
