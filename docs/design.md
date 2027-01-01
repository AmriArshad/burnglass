# Design

Burnglass looks like the energy bar of an old game console: square blocks, one heavy number, and an hourglass whose sand burns away. Bold and playful in shape, quiet in everything else.

## Rules for every screen

1. **One big number.** The most pressing limit (the highest percent that is still true) is the heaviest thing on the screen. Everything else is smaller or lighter.
2. **Colour is never the only signal.** Each state also has its own shape or word.
3. **No guess looks like a fact.** Not known is a dash and dots. Old is grey and says its age.
4. **Space and thin lines**, no cards, boxes or shadows.
5. **Square corners** on everything that we draw: whole pixels, no gradients, no round ends.
6. **Motion only when a value changes**: at most `Kirigami.Units.longDuration`, ease out. The first value is simply there. When animations are off in the system, that duration is 1, so test for `> 1`.
7. No sunburst, spark or other shape that looks like Anthropic's artwork.

## Shared parts, in `shared/`

| Part | Use |
| - | - |
| `Hourglass` | The mark. A grid of 7 by 10 blocks; `block` sets the size. The bottom sand is what is used, the top sand is what is left, and the areas are the true percentage, the falling grain included. One per screen. |
| `SegmentMeter` | The bar for every percentage: limits, and shares of models. 10 blocks of 10% each, or 5 when it is narrower than 48 pixels. |
| `Figure` | Numbers and short labels, as tall as their digits, with tabular figures. `reserve: "100%"` keeps the place of the longest text, so nothing moves. `fit` makes a long text smaller. |

They take their colours from outside. The panel passes `Kirigami.Theme` colours, the drop-down passes `Mocha` colours.

## Colours

In the drop-down, use the meanings in [`Mocha.qml`](../package/contents/ui/shared/Mocha.qml), not the colour names.

| Meaning | Drop-down | Panel |
| - | - | - |
| Brand: the product name, the chosen tab, the graph, share bars | `accent` (peach) | not used |
| Level, in bars and in the sand that is used: normal, near, reached | `level.normal`, `.near`, `.reached` | `positiveTextColor`, `neutralTextColor`, `negativeTextColor` |
| Numbers | `text` | `textColor` |
| Labels | `subtext0` | `textColor`, 75% |
| Sand that is left | `surface2` | `textColor`, 30% |
| Empty blocks | `surface0` | `textColor`, 22% |
| Old reading: number | `oldText` (overlay1) | `textColor`, 65% |
| Old reading: blocks and used sand | `oldFill` (overlay0) | `textColor`, 70% and 60% |
| Not known: the dash and the dots | `unknown` (overlay0) | `textColor`, 65% and 50% |
| Lines | `line` | `textColor`, 25% |

Green, yellow and red in bars and sand mean a level and nothing else. So the sand is red at 100%, in the panel and in the drop-down. Numbers keep the text colour at every level, because the level colours are too weak for text on a light panel. Token types have their own colours in `tokenType`.

## Values and their shapes

| State | Number | Bar | Hourglass |
| - | - | - | - |
| Normal | `42%` | full blocks, then dim blocks | sand in both bulbs |
| Zero | `0%` | dim blocks | all sand at the top |
| Nearly used | label in bold with `!` | full blocks, near colour | almost empty top |
| Reached | `100%`, label in bold with `!` | one solid bar without gaps | empty top |
| Old reading | paler, with "3h old" beside it | half-height grey blocks | grey sand |
| Not known, or the window has reset | `–` | a dot for each block | no sand, paler frame |

- A bar never looks full below 100%, and never empty above 0%.
- Only time makes a reading grey. After a sign-out the last reading keeps its colours and its age ("read 2m ago"), and turns grey when it gets old.
- After `resets_at` the old percent is not shown at all.
- A token count that may be behind is paler, also when some of the logs cannot be read. Yesterday's count is never shown as today's.

## Type

The user's own font. Sizes are multiples of the normal text size (`Mocha.textSize`), so they follow the system setting.

| Use | Size | Weight |
| - | - | - |
| The one big number | 5.5 × (`heroSize`) | Black |
| The period's total | 2 × | Bold |
| Numbers beside a bar | 1.4 × | Bold |
| Product name | 1.4 × | Bold |
| Section titles, where one is needed | 1 × | Bold |
| Text | 1 × | Normal |
| Labels, ages, the quiet line | 0.88 × (`smallSize`) | Normal |

In the panel the sizes follow its thickness, up to 2.3 times the user's font.

## Space

`Mocha.margin` around the drop-down, `Mocha.gap` between rows, two gaps and a `line` between sections. A label sits one small space above its number, and a bar one small space below it. Bars are 14 pixels high under the big number, 8 elsewhere.

## Words

- Short, plain and in sentence case: "5-hour limit", "Weekly limit", "today". Panel labels: "5h", "week", "today".
- Say what is: "Not signed in", "Claude Code not found", "Claude Code too old", "No plan limits", "has reset since the last reading".
- Percent is always "used", never "left".
- Ages: "read 2m ago". Old ones begin with "Old reading".
- Never a daily percentage. Today is a token count, "on this computer".
- Cost is "estimated", with `≥` when it is partial. A model without a price says "no price".
- No blame, no jokes in errors, no exclamation marks in sentences.

## The panel

Order: hourglass, 5-hour limit, weekly limit, a line, today's tokens. Another limit, such as one for a single model, joins only from the moment it is nearly used. When the widget itself is at least 40 pixels high (Plasma keeps a margin, so that is a panel of about 50), and in vertical panels, labels stand above the numbers. Narrow vertical panels leave out the percent sign to keep the digits big. The width stays the same while the numbers change; only another state changes it.

The user can turn off each part: 5-hour limit, weekly limit, today's tokens, hourglass. One always stays. What that changes:

- A limit that is turned off still joins from the moment it is nearly used, as the limit for a single model does. So it does not stop the work unseen.
- That needs a reading that is true now. When the reading is old or there is none, and neither a limit nor the hourglass is on, the hourglass joins: grey with the age, or empty.
- The hourglass shows the most pressing limit of those in the panel, so that it fits the numbers beside it. Without any limit beside it, it shows the most pressing one of the 5-hour and the weekly limit.
- Words about a broken setup always show. "No plan limits" is not a fault, and does not show when only the tokens are on.
- The tooltip keeps everything.

Problems with setup replace the limits by a few words, on the same line as the token count. After a sign-out the old limits are then only in the tooltip and the drop-down. The tooltip has the exact values, reset times and ages, in at most eight lines, because Plasma cuts the rest.

## The drop-down (features 7, 8 and 9)

28 grid units wide (about 500 pixels), at least 22, and both grow with a large font. As high as its content, up to 46 grid units and 90% of the screen, and never lower or higher; then the whole content scrolls together, heading included, with no scrolling areas inside it. Aim for limits and graph without scrolling.

```text
Burnglass  Sample data                          read 2m ago
───────────────────────────────────────────────────────────
 ▛▀▀▀▀▀▜   42% used            <- 5.5 ×, Black
 ▙     ▟   5-hour limit              resets in 2h 13m · 14:13
  ▚▒▒▒▞    ■■■■■■■■■■■■■■■□□□□□□□□□□□□□□□□□□□□□
   ▌▒▐
  ▞   ▚    Weekly limit    resets in 3d 5h · Sun 17:00    27%
 ▛▄▄▄▄▄▜   ■■■■■■■■■□□□□□□□□□□□□□□□□□□□□□□□□□□□
 ▙█████▟   Weekly limit, Opus  resets in 3d 5h · Sun 17:00  12%
           ■■■■□□□□□□□□□□□□□□□□□□□□□□□□□□□□□□□□
───────────────────────────────────────────────────────────
1 month  90 days  1 year  All time            Tokens  Cost
612M tokens                    <- 2 ×, Bold
      ▂▅▇▃    ▂▆█▅▃
▂▄▅▃▆█████▅▂▄███████▆▃         <- square steps, peach
16 Dec                                              14 Jan
───────────────────────────────────────────────────────────
Input       Cache read   Cache write   Output      Replies
5.2M        560M         36M           6.4M        4,310
▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬
Estimated cost            Estimated cache savings
$500.10                   $1,640
───────────────────────────────────────────────────────────
Model           Share of tokens    Tokens     Est. cost
Opus 4.1        ■■■■■■□□□□     54%    331M        $412.10
Sonnet 4.5      ■■■□□□□□□□     32%    198M         $88.00
───────────────────────────────────────────────────────────
The history counts Claude Code on this computer only. ...
```

Pictures: [the whole drop-down](screenshots/dropdown.png), [the limits in each state](screenshots/dropdown-limits.png), [totals and models](screenshots/dropdown-totals.png), [setup](screenshots/setup.png).

- **Limits.** The hourglass and the big number belong to the most pressing limit. The others follow in the server's order, each as one row with its bar. When every limit is unknown, the big number is a dash.
  - The hourglass takes up to a quarter of the width and is as high as the rows allow. Its frame is `subtext0`, so that the number stays the heaviest.
  - A word beside the big number says the state: "used", "used, near the limit", "used, limit reached", "used at the last reading".
  - When name, reset time and percent do not fit on one line, the reset time goes below the name in every row.
- **Problems** stand under the heading, each with a "!". When reading the limits failed, a button in words says "Read the limits again".
- **Old reading.** Every limit keeps its row, in the old colours, and the age in the heading begins with "Old reading".
- **Graph.** The period also applies to the totals and the models below it. The chosen period and unit are peach and bold with a line under them, so that colour is not the only signal. [How it looks](screenshots/history-graph.png).
  - **Exact number.** A thin vertical line marks the day under the pointer, and the total in the heading is replaced by the date and the exact number of that day: "Tue 12 Jan · 31,204,518 tokens". No floating box. It goes back when the pointer leaves. With keyboard focus, the left and right arrows move the line, and Escape removes it.
  - **Incomplete period.** When `first_day` is later than the first day of the graph, a small text beside the total (below it when there is no room) says "history starts 14 Dec".
    The time before the first day is empty and has no ground line, because "not known" is not "no use". "All time" begins at the first day, but shows at least 7 days.
  - **Steps.** One for each day, from zero, cut into blocks. Scale: one thin line at a round number that no step goes over, with its value above it. Any use is at least one pixel high.
  - **Too many days.** When a day would be narrower than one pixel, a step is 7 days, counted back from today. When that is too narrow as well, it is a calendar month. The screen then says "each step is 7 days", and the heading names the days: "4 – 10 Jan 2027 · 131,204,518 tokens".
  - **Missing prices.** A grey dot above a step means that the step is a lower bound. A dot on the ground means that nothing on that day has a price. When steps have no gaps between them, as in a year by day, the dots stand in one row below the ground line instead. A line below the graph explains the dots.
  - **Keyboard focus.** The chosen word gets a second line above it. In the graph the scale line and the ground line become bright.
  - **Loading.** While a history that exists is loading, its place stays free, so that the drop-down does not jump.
  - **First scan.** While `backend.running` has `scan` and there is no usage yet, graph, totals and models give way to one line: "Reading Claude Code's logs…". Not "nothing read yet", and no zeros.
- **Totals.** "Cache write" is one column with one sum. Its label has two small swatches, for 5 minutes and 1 hour, and the stacked bar keeps both colours. Every other label has one swatch. All colours are in `tokenType`. Below the bar: the estimated cost and the cache savings. While the graph shows cost, its heading has the cost, so "All tokens" takes that place here. Without any history, totals and models are hidden, and the history section says why.
- **Models.** Share bars are peach, because a share is not a level. Share and order follow the chosen unit. A model without a price has no share of the cost: a dash and dots.
- **Setup** (`SetupView`): one sentence and one button. The button is a solid peach block, the only one in the drop-down. What else is possible, such as "Check again", is a quiet underlined word beside it. "Check again" always shows a result: when nothing changed, the sentence says "still". It says so only when Claude Code was asked and gave that answer. When nobody asked because a sign-in window is open, it says "A sign-in window is still open".
  - Three small blocks below say how far the user is: Claude Code, sign-in, first reading. Full is done, a frame is now, dim comes later. Only without an old reading.
  - While setup explains what is wrong, the same problem is not also shown in the heading. After a sign-in it says so once, above the limits, until the drop-down closes.
  - Without a reading it takes the place of the limits, and has an hourglass without sand.
  - With an earlier reading (signed out, or Claude Code missing or too old) it stands above the limits. They stay visible with their age, and the only hourglass is theirs.

## The settings window

It looks like Plasma's own settings, not like the drop-down: Kirigami's form, the user's theme, no `Mocha`. Each group has one small explanation under it. The result of an import stands right below its buttons, can be closed, and "nothing new" counts as a success.

![The settings window, light and dark](screenshots/settings.png)
![The panel with parts turned off](screenshots/panel-choices.png)
