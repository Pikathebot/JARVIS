Jarvis is a private, local-first assistant that lives on one Windows 11 laptop. Its interface is **iOS 26 Liquid Glass on the desktop**: panels are real glass, drawn by Jarvis's own renderer from the live desktop behind the window. The personality is a **calm instrument**: quiet chrome, one blue accent, and exact numbers set in tabular figures. It is a tool that measures what it is doing and says so plainly.

## Principles

1. **Content first, chrome recedes.** Glass panels float 8px apart over the desktop. Chrome uses `label-secondary` and icons; colour is spent only on the accent and on status.
2. **One accent.** `accent` (iOS system blue) marks what is selected, focused, primary or live. Nothing else is blue, and no other hue plays accent.
3. **Measure, don't decorate.** Numbers the system measured (tokens, tok/s, VRAM, context) are set in `data` or `metric` with tabular figures, with units spelled out, and are never rounded into adjectives.
4. **Status is always a word, an icon and a colour,** in that order of importance.
5. **Concentric shapes.** Every corner is its parent's radius minus the inset. Controls are capsules.

## Voice and content

- Plain, brief and specific. Status is a noun or a short clause: "Offline", "Starting the backend", "Running", "Completed", "Failed", "Needs your approval".
- Sentence case everywhere: "Recent sessions", "Local folders", "Active backend". Jarvis does not use ALL CAPS labels.
- Detail rows are `Label` in `label-secondary` over a value in `label` (or in `data` when it is measured). Use an em dash for "not known yet".
- Say what the model can see and do: "Defiant Fable 9B will see the image directly", not "Image support enabled".
- A switch's caption names its current state and what that means: "On · 5.1 GB freed for your game", "Auto · yields VRAM to other apps", "Paused while Game mode is on". Never a bare "On/Off", and never one label for both directions ("Game mode on/off").
- No emoji in the interface. Icons come from Segoe Fluent Icons (see Iconography).

## Colour

- **Themes:** `dark` (the default), `light` (light glass) and `high-contrast` (AAA). Every colour token has a value in each theme; build with tokens only and all three come for free.
- **Text ramp:** `label` for anything the user reads first; `label-secondary` for details, section headers, field labels and footnotes; `placeholder` in empty fields; `label-tertiary` only for disabled text and decoration (3.3:1).
- **Accent:** `accent` for marks (selection, puck, slider fill, meters, the streaming caret); `accent-text` for links and accent text; `accent-fill` behind white `on-accent` labels (the primary button and the user's bubble).
- **Status:** `status-success` completed or healthy; `status-warning` running, throttled or needs approval; `status-error` failed, critical or offline; `status-info` notices; `status-neutral` idle or unknown. Light glass uses darkened, text-safe variants. Success and error are told apart by icon and word, never by hue alone.
- **Window buttons:** `window-close`, `window-minimize` and `window-maximize` colour the three traffic-light dots (WindowControls); `window-control-inactive` greys them while another window is in front; `window-control-glyph` draws their symbols. These are the only fixed hues outside status.
- **Meters:** `meter-normal` under the soft limit, `meter-high` past it (VRAM 88%, GPU 90%), `meter-critical` at the eviction line, on `meter-track`.
- **Code:** `surface-code` blocks with `syntax-string`, `syntax-number`, `syntax-keyword`, `syntax-type` and `syntax-comment`; inline code in `accent-text`.
- Glass sits over the live desktop, so the real ground varies. Contrast figures in token notes are measured against `glass-tint`. Any panel whose XAML text must read over an arbitrary desktop uses thick glass.

## Type

- The Windows system face in its optical sizes, the same idea as SF Pro Display and Text: `display` (Segoe UI Variable Display) for 20px and up, `text` for running text, `small` for 11px. `mono` is Cascadia Mono.
- The scale: `large-title` 28 · `title-1` 22 · `title-2` 20 · `title-3` 17 · `headline` 15/600 · `message` 15 · `button-label` 14/600 · `body` 13 · `body-emphasis` 13/600 · `footnote` 12 · `caption` 11. **Nothing is smaller than 11px.**
- Chat reads at `message` 15/22. Chrome runs at `body` 13. Section headers are `body-emphasis` in `label-secondary`, in sentence case.
- Measured numbers use `data` (mono 12) inline or `metric` (display 22/600) as a readout, always with tabular numerals (`Typography.NumeralAlignment="Tabular"` in WinUI).
- Markdown in replies maps to `title-1`, `title-2`, `title-3` and `headline` for `#` to `####`; body is `message`; code is `code-block` and `code-inline`.

## Space and shape

- A 4px grid: `space-4` icon to label, `space-8` between panels and list items, `space-12` row padding, `space-16` panel padding, `space-24` sheet padding.
- Panels and bubbles are `radius-18`; rows inset 8 inside them are `radius-10`; sheets, the popover, the HUD and the startup card are `radius-26`; cards in a sheet are `radius-14`; every control is `radius-pill`.
- Control heights: `control-28` row actions, `control-36` header buttons and segmented tracks, `control-44` the composer and primary actions. Icon-only controls are circles.

## Material

- **Clear glass** (`glass-clear-tint`, no frost): controls resting on a panel. When pressed, clear glass brightens (`glass-press-wash`) and lifts (scale 1.06, `shadow-control-lift`). It never darkens.
- **Regular glass** (`glass-regular-tint` over `glass-regular-frost`): the sidebar, header, messages, composer and assistant bubbles.
- **Thick glass** (`glass-thick-tint`, `glass-thick-frost`): sheets, the popover and the HUD.
- **Accent glass** (`glass-accent-tint` toward `accent-fill`): the primary button and the user's bubble.
- Light glass tints harder (`glass-light-regular-tint`, `glass-light-thick-tint`), because black text over a dark desktop needs more body.
- High contrast tints hardest (`glass-hc-*`), halves refraction, drops shadows and draws `outline` on every control.
- **System acrylic, not glass, for short-lived windows.** The tray popup (TrayPopup) is its own small window that lives a few seconds. A liquid-glass window must be capturable and renders every frame, which is too much for a menu, so it is plain XAML on the Windows desktop acrylic backdrop, with the same tokens, type and rows as everything else. Liquid glass stays for the main window, the HUD and anything that stays on screen.

## Adaptive glass

A fixed tint and fixed text colours cannot read over every desktop: dark regular glass over a white window leaves white text at about 1.5:1. Jarvis adapts in two ways, working together. The renderer measures the mean relative luminance of the blurred desktop under each slab; the blur pre-pass already has it at low resolution.

- **Appearance flipping, for small chrome.** As iOS 26 toolbars do, these slabs switch between dark and light appearance (glass tint and text colours together) with what is behind them: the **header, the composer, the HUD, awareness toasts and the workspace popover**, and every control on them. A slab turns light when the luminance under it rises above `glass-flip-to-light`, and dark again below `glass-flip-to-dark`. The gap between the two is a dead zone, and the luminance must stay past a threshold for `glass-flip-dwell` before anything changes. The tint eases over `glass-flip-ease`; the text switches at its midpoint. In WinUI this is the slab setting `RequestedTheme` on its own content, so every `ThemeResource` brush inside re-resolves; nothing is recoloured by hand.
- **Adaptive tint, for reading areas.** The **sidebar, the message list and its bubbles, the right panel, sheets and the startup card** never flip: changing a whole conversation's colours mid-read is worse than a heavier pane. They keep the user's theme and raise their tint until `label-secondary` reaches `glass-adaptive-contrast`. The same rule runs under the flipping slabs as a safety net for the moments inside the dead zone.
- **Tints are floors.** The theme's tint values are minimums; adaptive tint only ever adds to them.
- **High contrast never flips.** It holds its appearance and raises tint toward the 7:1 target.
- **The user's theme is the resting state.** In the light theme the flipping slabs rest light and go dark over dark content; in the dark theme it is the reverse.
- The mark, the accent and status colours follow the slab's current appearance, so use the tokens rather than fixed colours inside a flipping slab.
- Depth comes from glass layers, not shadows: `layer-panel`, then `layer-control`, `layer-popover` and `layer-sheet`. A shape only covers and frosts lower layers.
- XAML always paints above the glass, so glass cannot frost XAML text. Popups, flyouts and `ContentDialog` paint above the window, so glass controls inside them are invisible; use inline panes instead.

## Motion

- Springs, not easing curves. Button press 630/20, release 284/15, hover 260/22; segmented puck 600/30; slider 700/53.
- Thumbs lift into lenses while held (toggle ×1.35, up to ×1.65 mid-flip; slider ×1.69) and stretch along their travel.
- A tap is anything within 6 DIP of the press; a drag starts at 4 DIP.
- Sheets fade the window's XAML behind them rather than blur it. Nothing moves on its own except the streaming caret and live meters.

## Iconography

- **Segoe Fluent Icons**, the Windows 11 system icon font: a `FontIcon` with the glyph, at `icon-16` in rows, `icon-20` in the header and composer, and `icon-12` in badges. It is always in the colour of the text beside it, or in `accent` when the icon is the selected state.
- The set, by role:

| Role | Glyph | Name |
| --- | --- | --- |
| Sidebar | `E700` | GlobalNavigationButton |
| New session / add | `E710` | Add |
| Close / remove | `E711` | Cancel |
| Settings | `E713` | Setting |
| Microphone | `E720` | Microphone |
| Attach | `E723` | Attach |
| Send | `E724` | Send |
| Stop generating | `E71A` | Stop |
| Copy | `E8C8` | Copy |
| Folder / workspace | `E8B7` | Folder |
| Image | `E91B` | Photo |
| Tool step | `E90F` | Repair |
| Completed | `E73E` | CheckMark |
| Warning / needs approval | `E7BA` | Warning |
| Error | `EA39` | ErrorBadge |
| Notice | `E946` | Info |
| Running | `E895` | Sync |
| Expand | `E70D` | ChevronDown |
| Collapsed row (opens) | `E76C` | ChevronRight |
| Search sessions | `E721` | Search |
| More (row actions) | `E712` | More |
| Rename | `E70F` | Edit |
| Remembered (memory line) | `E718` | Pin |
| Forgot (memory line) | `E74D` | Delete |
| Ephemeral chat | `ED1A` | Hide |
| Voice mode | `E945` | LightningBolt |
| Game mode | `E7FC` | Game |
| Governor | `EA18` | Shield |
| Open Jarvis | `E8A7` | OpenInNewWindow |
| Show HUD | `E7F4` | TVMonitor |
| Free VRAM | `E950` | Component |
| Quit Jarvis | `E7E8` | PowerButton |
| Remote (Settings: phone and iPad) | `E8EA` | CellPhone |
| Updates (Settings: llama.cpp and voice packages) | `E896` | Download |

- **The mark** is a blue orb seen through a pane of glass: Jarvis's presence behind the material it is made of. Use `jarvis-mark` on dark and high-contrast grounds and `jarvis-mark-on-light` on light glass, at 24px or larger, with clear space of a quarter of its size. Set the name beside it in `title-3` (sidebar) or `large-title` (startup), in `label`. `jarvis-app-tile` is the app icon. Don't recolour, rotate or outline the mark, and don't set the name inside it.
- Avatars are circles on `surface-avatar`: the user's initial, and Jarvis's mark in place of the "J".

## Phone and iPad

Jarvis also runs as a web app on the user's phone and iPad, served by the PC over their Tailscale network (Mobile). It uses the same colour, space, radius and material tokens; only three things change for touch. Text is the device's own face in the `Touch` styles (chat `touch-message` 16, nothing under 12px). Icons are inline SVG drawings of the same roles, because Segoe Fluent Icons isn't on those devices. Every control is at least `control-44`. Glass is CSS backdrop blur over the page's `glass-tint` ground, and since a browser can frost text, the transcript scrolls under the bars there. Remote turns ask for approval more often than the desktop does, and each of those cards says "From your phone:".

