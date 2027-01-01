// The drop-down's look: Catppuccin Mocha colours (https://catppuccin.com/palette, MIT).
// The panel must not use this. It follows the user's Plasma theme.
pragma Singleton
import QtQuick
import org.kde.kirigami as Kirigami

QtObject {
    readonly property color rosewater: "#f5e0dc"
    readonly property color flamingo: "#f2cdcd"
    readonly property color pink: "#f5c2e7"
    readonly property color mauve: "#cba6f7"
    readonly property color red: "#f38ba8"
    readonly property color maroon: "#eba0ac"
    readonly property color peach: "#fab387"
    readonly property color yellow: "#f9e2af"
    readonly property color green: "#a6e3a1"
    readonly property color teal: "#94e2d5"
    readonly property color sky: "#89dceb"
    readonly property color sapphire: "#74c7ec"
    readonly property color blue: "#89b4fa"
    readonly property color lavender: "#b4befe"
    readonly property color text: "#cdd6f4"
    readonly property color subtext1: "#bac2de"
    readonly property color subtext0: "#a6adc8"
    readonly property color overlay2: "#9399b2"
    readonly property color overlay1: "#7f849c"
    readonly property color overlay0: "#6c7086"
    readonly property color surface2: "#585b70"
    readonly property color surface1: "#45475a"
    readonly property color surface0: "#313244"
    readonly property color base: "#1e1e2e"
    readonly property color mantle: "#181825"
    readonly property color crust: "#11111b"

    // What a colour means. Use these in the sections, so that all of them agree.
    readonly property color accent: peach
    readonly property color line: surface0
    readonly property var level: ({ normal: green, near: yellow, reached: red })
    // An old reading, and a value that is not known
    readonly property color oldText: overlay1
    readonly property color oldFill: overlay0
    readonly property color unknown: overlay0
    readonly property var tokenType: ({
        input: blue,
        cache_read: teal,
        cache_write_5m: mauve,
        cache_write_1h: pink,
        output: peach
    })

    readonly property int gap: Kirigami.Units.largeSpacing
    readonly property int margin: Kirigami.Units.gridUnit
    // Not read-only, so that the tests can try a large font
    property int textSize: Kirigami.Theme.defaultFont.pixelSize > 0
        ? Kirigami.Theme.defaultFont.pixelSize : Math.round(Kirigami.Units.gridUnit * 0.75)
    readonly property int smallSize: Math.round(textSize * 0.88)
    readonly property int titleSize: Math.round(textSize * 1.4)
    readonly property int heroSize: Math.round(textSize * 5.5)
}
