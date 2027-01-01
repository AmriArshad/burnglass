// One limit in the drop-down: its name, when it resets, the percent and the energy bar.
// The hero is the most pressing one. Its percent is the big number of the whole drop-down.
import QtQuick
import org.kde.kirigami as Kirigami
import "../shared"

Item {
    id: row

    required property var meter
    required property int now
    property bool old: false
    property bool hero: false
    // The reset time stands below the name, because there is no room beside it.
    property bool stacked: false

    readonly property bool known: !Format.hasReset(meter, now)
    readonly property string level: known && !old ? meter.level : "normal"
    readonly property bool alert: level !== "normal"
    readonly property string percentText: known ? Format.percent(meter.percent) : "–"
    readonly property string word: !known ? "" : old ? i18n("used at the last reading")
        : level === "reached" ? i18n("used, limit reached") : level === "near" ? i18n("used, near the limit") : i18n("used")
    readonly property string resetText: !known ? i18n("has reset since the last reading")
        : meter.resets_at === null ? i18n("reset time not known")
        : i18nc("resets in 2h 13m · 14:13", "%1 · %2", Format.resets(meter, now), Format.clock(meter.resets_at, now))
    // The width at which name, reset time and percent fit beside each other
    readonly property real roomNeeded: name.implicitWidth + 2 * Mocha.gap + reset.implicitWidth + numberRoom
    readonly property real numberRoom: hero ? 0 : small.implicitWidth + 2 * Mocha.gap

    implicitHeight: bar.y + bar.height

    Accessible.role: Accessible.StaticText
    Accessible.name: known ? i18n("%1: %2 %3, %4", meter.label, percentText, word, resetText)
        : i18n("%1: %2", meter.label, resetText)

    Figure {
        id: big
        visible: row.hero
        text: row.percentText
        size: Mocha.heroSize
        fit: row.width
        weight: Font.Black
        color: !row.known ? Mocha.unknown : row.old ? Mocha.oldText : Mocha.text
    }
    Text {
        id: used
        // Beside the big number, or below it when a large font leaves no room
        readonly property bool below: row.width > 0 && big.width + Mocha.gap + implicitWidth > row.width
        visible: row.hero && text !== ""
        x: below ? 0 : big.width + Mocha.gap
        y: below ? big.height + Mocha.gap : big.height - baselineOffset
        width: row.width - x
        text: row.word
        color: row.alert ? Mocha.text : Mocha.subtext0
        font.pixelSize: Mocha.textSize
        font.bold: row.alert
        elide: Text.ElideRight
        Accessible.ignored: true
    }

    Text {
        id: name
        y: !row.hero ? 0 : used.visible && used.below ? used.y + used.height + Kirigami.Units.smallSpacing : big.height + Math.round(1.5 * Mocha.gap)
        width: Math.min(implicitWidth, row.width - row.numberRoom
            - (row.stacked ? 0 : reset.implicitWidth + 2 * Mocha.gap))
        text: row.alert ? row.meter.label + "!" : row.meter.label
        textFormat: Text.PlainText
        maximumLineCount: 1
        elide: Text.ElideRight
        color: row.old ? Mocha.subtext0 : Mocha.text
        font.pixelSize: Mocha.textSize
        font.bold: row.alert
        Accessible.ignored: true
    }
    Text {
        id: reset
        x: row.stacked ? 0 : row.width - row.numberRoom - width
        y: row.stacked ? name.y + name.height : name.y + name.baselineOffset - baselineOffset
        width: row.stacked ? row.width : implicitWidth
        text: row.resetText
        wrapMode: Text.WordWrap
        color: Mocha.subtext0
        font.pixelSize: Mocha.smallSize
        Accessible.ignored: true
    }
    Figure {
        id: small
        visible: !row.hero
        x: row.width - width
        y: name.y + name.baselineOffset - height
        horizontalAlignment: Text.AlignRight
        text: row.percentText
        reserve: "100%"
        size: Mocha.titleSize
        weight: Font.Bold
        color: big.color
    }
    SegmentMeter {
        id: bar
        y: (row.stacked ? reset.y + reset.height : name.y + name.height) + Kirigami.Units.smallSpacing
        width: row.width
        height: row.hero ? 14 : 8
        gap: 2
        segments: 20
        known: row.known
        old: row.old
        percent: row.known ? row.meter.percent : 0
        fillColor: row.old ? Mocha.oldFill : Mocha.level[row.level]
        trackColor: row.known ? Mocha.surface0 : Mocha.unknown
    }
}
