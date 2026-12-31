// Limits in the drop-down (feature 7). Stub.
import "../shared"

SectionStub {
    required property Backend backend
    readonly property var reply: backend.reply

    title: i18n("Limits")
    detail: reply ? i18np("%1 limit in this reading", "%1 limits in this reading", reply.limits.meters.length) : ""
}
