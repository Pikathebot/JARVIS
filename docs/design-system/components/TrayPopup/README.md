TrayPopup is the tray icon's popup: who Jarvis is and what state it is in, the two numbers the governor watches, the Game mode and Governor switches, and the everyday actions, opened above the tray like Steam's.

**Consumer provides:** the status (word, colour and model name), VRAM and RAM used and total, the Game mode and Governor states, and handlers for Open, Show HUD, Free VRAM, Settings and Quit.

A 320px window, right-aligned to the tray icon and 12px above the taskbar, on the Windows desktop acrylic backdrop (see Material: a menu that lives a few seconds is not worth a liquid-glass window). It closes when it loses focus or on Esc. Its corners and shadow are the window's own (Windows 11 rounds a window at 8px), not a token. Padding `space-8`; everything inside uses the system's tokens:

1. **Header.** The mark at 32px, "Jarvis" in `headline`, and under it an 8px status dot with a `footnote` line in `label-secondary`: "Ready · Defiant Fable 9B" (`status-success`), "Game mode · no model loaded" (`status-warning`), "Offline" (`status-error`), "Connecting…" (`status-neutral`). The word always says what the dot shows.
2. **Meters.** One `fill-tertiary` box, `radius-10`, `space-12` padding: VRAM and RAM as `footnote` labels with `data` values ("6.7 / 8.0 GB", tabular) over 6px meters on `meter-track`. VRAM fills `meter-normal`, `meter-high` past the soft limit; RAM fills `gray`.
3. **Switches.** Rows of 52px: a 20px icon (`E7FC` Game, `EA18` Shield), the name in `body`, a `footnote` caption that names the current state ("Off · unloads the model for games", "On · 5.1 GB freed for your game"; "Auto · yields VRAM to other apps", "Off · ignores load", "Paused while Game mode is on") and a switch. While Game mode is on, its icon turns `status-warning`.
4. **Actions.** 40px `body` rows with a 16px icon, `radius-10` hover on `fill-tertiary`: Open Jarvis (`E8A7`), Show HUD (`E7F4`, with "Ctrl+Shift+J" in `data`), Free VRAM (`E950`; disabled with "Nothing loaded" while Game mode is on), Settings (`E713`). A `separator`, then Quit Jarvis (`E7E8`).

Left-click and double-click on the tray icon still open the main window; right-click opens this popup. It replaces the native menu, whose fixed "Game mode on/off" label could not follow the state.

**In code** (`TrayPopupWindow.xaml`, building 2026-10-20): the switches are WinUI `ToggleSwitch`, because glass controls cannot draw in a non-glass window; they take `toggle-on` / `toggle-off` through the theme. Its action rows use `CornerRadius` 8, which should be `radius-10`.

_Static rendition on a stand-in desktop. Icons render only where Segoe Fluent Icons is installed (Windows 11)._
