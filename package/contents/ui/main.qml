// SPDX-License-Identifier: GPL-3.0-or-later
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

    PanelSummary {
        id: panelSummary
        backend: source
        wantSession: Plasmoid.configuration.panelSession
        wantWeek: Plasmoid.configuration.panelWeek
        wantTokens: Plasmoid.configuration.panelTokens
        wantHourglass: Plasmoid.configuration.panelHourglass
    }

    toolTipMainText: panelSummary.title
    toolTipTextFormat: Text.PlainText
    toolTipSubText: panelSummary.tooltip
    // A path, because the theme has no icon of ours.
    Plasmoid.icon: decodeURIComponent(Qt.resolvedUrl("../icons/burnglass.svg").toString().replace(/^file:\/\//, ""))

    preferredRepresentation: compactRepresentation

    compactRepresentation: PanelView {
        summary: panelSummary
        vertical: Plasmoid.formFactor === PlasmaCore.Types.Vertical
        expanded: root.expanded
        onToggled: open => root.expanded = open
    }

    fullRepresentation: PopupView {
        backend: source
        onCloseRequested: root.expanded = false
    }

    onExpandedChanged: {
        if (root.expanded) {
            source.opened();
        }
    }
}
