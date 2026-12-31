pragma ComponentBehavior: Bound
// Wiring only: the backend, the panel view and the drop-down.
import QtQuick
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.plasmoid
import "panel"
import "popup"
import "shared"

PlasmoidItem {
    id: root

    Backend {
        id: source
        intervalSeconds: Plasmoid.configuration.limitMinutes * 60
        sampleState: Plasmoid.configuration.sampleState
    }

    toolTipMainText: "Burnglass"
    toolTipTextFormat: Text.PlainText
    toolTipSubText: {
        const reply = source.reply;
        if (!reply) {
            return i18n("Loading");
        }
        const lines = reply.limits.meters.map(m => Format.hasReset(m, source.now)
            ? i18n("%1: %2", m.label, Format.resets(m, source.now))
            : i18n("%1: %2, %3", m.label, Format.percent(m.percent), Format.resets(m, source.now)));
        lines.push(i18n("Limits: %1", Format.age(reply.limits.read_at, source.now)));
        return (reply.sample ? [i18n("Sample data")] : []).concat(lines).join("\n");
    }

    preferredRepresentation: compactRepresentation

    compactRepresentation: PanelView {
        backend: source
        vertical: Plasmoid.formFactor === PlasmaCore.Types.Vertical
        onToggled: root.expanded = !root.expanded
    }

    fullRepresentation: PopupView {
        backend: source
    }

    onExpandedChanged: {
        if (root.expanded) {
            source.opened();
        }
    }
}
