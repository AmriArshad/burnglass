pragma ComponentBehavior: Bound
// The widget in the panel: the hourglass, the limits and today's tokens, as far as the user
// wants them (PanelSummary decides).
// Colours come from the Plasma theme only. docs/design.md says why it looks like this.
import QtQuick
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import "../shared"

MouseArea {
    id: panel

    required property PanelSummary summary
    required property bool vertical
    // Whether the drop-down is open
    property bool expanded: false
    // The user's font sets the upper limit of the text sizes.
    property font userFont: Kirigami.Theme.defaultFont
    signal toggled(bool open)

    // --- Sizes. Everything follows the panel's thickness, and stops at 2.3 times the user's font.
    readonly property real thickness: vertical ? width : height
    readonly property real userSize: userFont.pixelSize > 0 ? userFont.pixelSize : userFont.pointSize * 96 / 72
    readonly property bool stacked: vertical || thickness >= 40
    readonly property int pad: Math.max(1, Math.round(thickness * 0.06))
    readonly property int meterHeight: Math.max(3, Math.min(8, Math.round(thickness * (vertical ? 0.13 : 0.12))))
    readonly property int gap: Math.max(2, Math.round(thickness * 0.07))
    // How wide "100%", "100" and digits are in this font, for a size of one pixel
    readonly property real signRatio: withSign.advanceWidth / 100
    readonly property real plainRatio: noSign.advanceWidth / 100
    readonly property real digitRatio: -noSign.tightBoundingRect.y / 100
    readonly property real inner: thickness - 2 * pad
    readonly property bool sign: !vertical || inner / signRatio >= 16
    readonly property int labelSize: Math.floor(vertical ? Math.max(8, Math.min(userSize, thickness * 0.25))
        : stacked ? Math.max(9, Math.min(userSize, thickness * 0.24)) : Math.min(userSize, thickness * 0.42))
    readonly property int numberSize: Math.floor(Math.min(2.3 * userSize,
        vertical ? inner / (sign ? signRatio : plainRatio)
        : stacked ? (inner - meterHeight - gap - Math.max(gap, Math.round(labelSize * 0.3))
            - labelSize * digitRatio) / digitRatio
        : Math.min(thickness * 0.58, (inner - meterHeight - gap) / digitRatio)))

    readonly property color ember: glass.level === "reached" ? Kirigami.Theme.negativeTextColor
        : glass.level === "near" ? Kirigami.Theme.neutralTextColor : Kirigami.Theme.positiveTextColor

    Layout.minimumWidth: vertical ? 0 : content.implicitWidth + 2 * Kirigami.Units.smallSpacing
    Layout.maximumWidth: vertical ? Infinity : Layout.minimumWidth
    Layout.minimumHeight: vertical ? content.implicitHeight + 2 * Kirigami.Units.smallSpacing : 0
    Layout.maximumHeight: vertical ? Layout.minimumHeight : Infinity

    activeFocusOnTab: true
    Accessible.role: Accessible.Button
    Accessible.name: summary.spoken
    Accessible.description: summary.tooltip
    Accessible.onPressAction: toggled(!expanded)

    // A press can close the drop-down by itself, so remember how it was before.
    property bool wasExpanded: false
    onPressed: wasExpanded = expanded
    onClicked: toggled(!wasExpanded)
    Keys.onPressed: event => {
        if ([Qt.Key_Space, Qt.Key_Enter, Qt.Key_Return, Qt.Key_Select].includes(event.key)) {
            panel.toggled(!panel.expanded);
            event.accepted = true;
        }
    }

    component Ruler: TextMetrics {
        font.family: Kirigami.Theme.defaultFont.family
        font.pixelSize: 100
        font.weight: Font.Black
    }
    Ruler {
        id: withSign
        text: "100%"
    }
    Ruler {
        id: noSign
        text: "100"
    }

    // Keyboard focus, as a line: the panel has no room for a frame.
    Rectangle {
        visible: panel.activeFocus
        anchors.bottom: parent.bottom
        width: parent.width
        height: 2
        color: Kirigami.Theme.focusColor
    }

    // A layout and not a positioner, because it keeps everything on whole pixels.
    GridLayout {
        id: content
        anchors.centerIn: parent
        columns: panel.vertical ? 1 : 20
        rowSpacing: Math.round(6 + panel.thickness * 0.08)
        columnSpacing: Math.round(6 + panel.thickness * 0.1)

        Hourglass {
            id: glass
            visible: panel.summary.showHourglass
            Layout.alignment: Qt.AlignCenter
            readonly property var limit: panel.summary.message ? null : panel.summary.pressing
            readonly property string level: limit ? limit.level : "normal"
            block: Math.max(1, Math.floor(panel.vertical ? Math.min(panel.inner / 7, 4) : (panel.thickness - 2) / 10))
            known: limit !== null
            percent: limit ? limit.percent : 0
            frameColor: Qt.alpha(Kirigami.Theme.textColor, known ? 0.9 : 0.6)
            usedColor: panel.summary.stale ? Qt.alpha(Kirigami.Theme.textColor, 0.6) : panel.ember
            leftColor: Qt.alpha(Kirigami.Theme.textColor, 0.3)
        }

        // Words in place of the limits. Beside the tokens they stand on the same line.
        Item {
            Layout.alignment: Qt.AlignCenter
            visible: panel.summary.message !== null && !panel.vertical
            implicitWidth: words.implicitWidth
            implicitHeight: panel.summary.showTokens ? tokens.implicitHeight : words.implicitHeight

            Figure {
                id: words
                y: parent.height - height
                text: panel.summary.message ? panel.summary.message.text : ""
                color: Kirigami.Theme.textColor
                size: Math.min(panel.userSize * 1.2, panel.thickness * 0.55)
                weight: panel.summary.message && panel.summary.message.alert ? Font.Bold : Font.Normal
            }
        }
        Text {
            Layout.alignment: Qt.AlignCenter
            visible: panel.summary.message !== null && panel.vertical
            Layout.preferredWidth: panel.inner
            text: panel.summary.message ? panel.summary.message.brief : ""
            textFormat: Text.PlainText
            wrapMode: Text.WordWrap
            horizontalAlignment: Text.AlignHCenter
            color: Kirigami.Theme.textColor
            font.family: Kirigami.Theme.defaultFont.family
            font.pixelSize: Math.min(panel.userSize, panel.inner * 0.42)
            font.weight: Font.Bold
            lineHeight: 0.85
            Accessible.ignored: true
        }

        Repeater {
            model: 3  // the third is there only when it matters

            LimitCell {
                Layout.alignment: Qt.AlignCenter
                required property int index
                limit: panel.summary.cells[index]
                visible: panel.summary.message === null && limit !== null
                pressing: limit !== null && panel.summary.pressing === limit
                old: panel.summary.stale
                stacked: panel.stacked
                sign: panel.sign
                numberSize: panel.numberSize
                labelSize: panel.labelSize
                meterHeight: panel.meterHeight
                gap: panel.gap
                fixedWidth: panel.vertical ? panel.inner : 0
            }
        }

        // How old, right beside the numbers that are old, and on the same line.
        Item {
            id: age
            Layout.alignment: Qt.AlignCenter
            readonly property string word: i18nc("an old reading, after its age: 3h old", "old")
            visible: panel.summary.showAge
            implicitWidth: panel.vertical ? panel.inner : ageLine.implicitWidth
            implicitHeight: panel.vertical ? ageStack.implicitHeight : tokens.implicitHeight

            Figure {
                id: ageLine
                visible: !panel.vertical
                y: panel.summary.showLimits || panel.summary.showTokens ? tokens.line - height
                    : Math.round((parent.height - height) / 2)  // only the hourglass is beside it
                text: panel.summary.oldAge ? panel.summary.oldAge + " " + age.word : age.word
                color: Kirigami.Theme.textColor
                size: panel.labelSize
                weight: Font.Bold
            }
            Text {
                id: ageStack
                visible: panel.vertical
                width: parent.width
                text: panel.summary.oldAge ? panel.summary.oldAge + "\n" + age.word : age.word
                textFormat: Text.PlainText
                horizontalAlignment: Text.AlignHCenter
                color: Kirigami.Theme.textColor
                font.family: Kirigami.Theme.defaultFont.family
                font.pixelSize: panel.labelSize
                font.weight: Font.Bold
                lineHeight: 0.9
                Accessible.ignored: true
            }
        }

        Rectangle {
            Layout.alignment: Qt.AlignCenter
            visible: panel.summary.showTokens
                && (panel.summary.message !== null || panel.summary.showHourglass || panel.summary.showLimits)
            Layout.preferredWidth: panel.vertical ? Math.round(panel.inner * 0.6) : 1
            Layout.preferredHeight: panel.vertical ? 1 : Math.round(panel.inner * 0.7)
            color: Qt.alpha(Kirigami.Theme.textColor, 0.25)
        }

        TokenCell {
            id: tokens
            Layout.alignment: Qt.AlignCenter
            visible: panel.summary.showTokens
            text: panel.vertical ? panel.summary.tokensBrief : panel.summary.tokensText
            old: panel.summary.tokensOld || panel.summary.tokens === null
            stacked: panel.stacked
            numberSize: panel.numberSize
            labelSize: panel.labelSize
            gap: panel.gap
            fixedWidth: panel.vertical ? panel.inner : 0
            // Beside the limits, its number stands on the same line as theirs.
            below: panel.vertical || !panel.summary.showLimits ? 0 : panel.gap + panel.meterHeight
        }
    }
}
