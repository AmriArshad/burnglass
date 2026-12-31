// Panel view (feature 4). Stub: the three numbers as plain text, or a dash when unknown.
import QtQuick
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import org.kde.plasma.components as PlasmaComponents
import "../shared"

MouseArea {
    id: panel

    required property Backend backend
    required property bool vertical
    signal toggled()

    readonly property string label: {
        const reply = backend.reply;
        if (!reply) {
            return "…";
        }
        const part = kind => {
            const meter = Format.meter(reply.limits, kind);
            return meter && !Format.hasReset(meter, backend.now) ? Format.percent(meter.percent) : "–";
        };
        const today = reply.usage_today ? Format.tokens(reply.usage_today.tokens.total) : "–";
        return [part("session"), part("weekly_all"), today]
            .join(vertical ? "\n" : "  ");
    }

    Layout.minimumWidth: vertical ? 0 : text.implicitWidth + 2 * Kirigami.Units.smallSpacing
    Layout.minimumHeight: vertical ? text.implicitHeight + 2 * Kirigami.Units.smallSpacing : 0

    onClicked: toggled()

    PlasmaComponents.Label {
        id: text
        anchors.centerIn: parent
        width: panel.vertical ? panel.width : implicitWidth
        horizontalAlignment: Text.AlignHCenter
        text: panel.label
        textFormat: Text.PlainText
        font: panel.vertical ? Kirigami.Theme.smallFont : Kirigami.Theme.defaultFont
        fontSizeMode: Text.HorizontalFit
        minimumPixelSize: 6
    }
}
