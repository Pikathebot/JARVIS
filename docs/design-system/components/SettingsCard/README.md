# SettingsCard

SettingsCard is the building block of the Settings sheet: a section header over a grouped card of rows, the way iOS Settings groups them. The Logs card in Settings → Developer is the largest one.

**Consumer provides:** the section title, the rows (a label, an optional `footnote` caption, and a control: GlassToggle, GlassSegmented, a text field or a button), and any footnote under the card.

- **Section header:** `body-emphasis` in `label-secondary`, sentence case, inset 4px.
- **Card:** `fill-tertiary`, `radius-14`, no border.
- **Row:** at least 44px, padding 14 × 10, `space-12` between its columns; the label in `body`, a caption in `footnote` / `label-secondary`, the control on the right. Switches run at `SwitchScale` 0.75.
- **Separator** between rows: 1px `separator`, inset 14px each side.
- **Footnote** under a card: `footnote` / `label-secondary`, wrapped, inset 4px. It says what the setting does and what it keeps ("they stay on this PC").

**The Logs card** (Settings → Developer, built 2026-10-19): a GlassSegmented `Backend | Model | Sidecars | App` above the card; a first row with the filter field ("Filter: text to find, then Enter"), "Warnings only" and "Follow" switches; under a separator, a 380px scrolling log in `data` / `label`, selectable, no wrapping, padding 14 × 10. Below the card: Refresh, Copy and Open folder buttons with a status line on the right, then the footnote. Follow re-reads every 2 s while the page shows and keeps the view at the end unless the reader scrolls up.

**The Notifications card** (Settings → Developer, built 2026-11-07, first section on the page): a section header "Notifications" over one row: a "Send test notification" button on the left and a `footnote` / `label-secondary` status line beside it ("Sent. It should appear at the bottom right of the chat." or "Could not send: …"). It puts a Notice-severity card ("Test notification") on the same stream as the briefing and the RAM and VRAM warnings, so the AwarenessToast can be tried without waiting for a real one.

**The Updates page** (Settings → Updates, built 2026-11-01): a top row with "Checked 3 min ago" (`footnote` / `label-secondary`) and a "Check for updates" button; nothing is fetched until it is pressed. While a job runs, an "In progress" card shows "Updating llama.cpp: Downloading" in `body`, a progress bar (indeterminate except while downloading) and "120 MB of 280 MB" in `footnote`, with Cancel (downloads only). Then one SettingsCard per tool, headed by its name (llama.cpp, Whisper and Kokoro, Bark and Laya): a first row with what the tool does, then one row per package (name in `body`; installed version in `data`, "4.8.1 → 4.8.4" when newer or "· up to date"; a held package captioned "Held: a CUDA build, kept as it is"), then an actions row: a status line on the left (StatusBadge mapping, icon at `icon-12` beside a `footnote`: the last result in `status-success` or `status-error`, a queued install "installs when Jarvis next starts" in `status-warning` with Sync, "An update is available." in `status-info`) and the buttons on the right: Roll back (tooltip "Back to build 11899") and "Update (267 MB)", or Cancel for a queued install. Buttons are disabled while any job runs. The footnote under the page says what Update stops, what it keeps and that torch stays.

_Static rendition. Glass controls are drawn by the D3D11 glass renderer (`Jarvis.Glass`)._

Personal assistance · 13 December 2026. Group automatic memory, optional suggestions and the evening summary in existing Settings cards. Use a body label, a secondary footnote explaining the current state and a GlassToggle on the right. Include review and correction of saved facts with their source. Quiet hours and suggestion limits apply to optional nudges. Requested reminders stay active. In Models, show the actual serving file, context and reasoning support. Label unknown compatibility as unverified.