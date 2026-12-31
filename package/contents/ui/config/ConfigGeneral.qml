// Settings (feature 11). Stub: only the reading interval.
import QtQuick.Controls as Controls
import org.kde.kcmutils as KCM
import org.kde.kirigami as Kirigami

KCM.SimpleKCM {
    property alias cfg_limitMinutes: limitMinutes.value

    // Plasma sets a value and a default for every entry in main.xml, and logs an error for
    // each one that is missing here.
    property int cfg_limitMinutesDefault
    property string cfg_sampleState
    property string cfg_sampleStateDefault

    Kirigami.FormLayout {
        Controls.SpinBox {
            id: limitMinutes
            Kirigami.FormData.label: i18n("Minutes between limit readings:")
            from: 5
            to: 120
        }
    }
}
