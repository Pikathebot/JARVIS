ArtifactPanel is the right-hand pane (the inspector of AppLayout): where an artifact Jarvis made is read, compared with its earlier versions, and taken out of the app. It holds artifacts only; files, instructions and memories live on ProjectPage, and the context meter is ContextLine in the toolbar.

**Consumer provides:** the artifact (title, type, content), its version list, and which version is shown.

It is a **reading surface, not a glass slab**: the same calm surface as the transcript, so long text and code read the way the chat does. Glass stays on chrome (the toolbar capsules that float on its top edge, as in AppLayout). Resizable by dragging its left edge; the width is remembered between launches.

Top to bottom:

1. **Header:** the artifact's title (`body-emphasis`, one line, trimmed) with its type under it (`footnote` / `label-secondary`, e.g. "Markdown", "Python"), then the pin and the close button (icon buttons, 12px glyphs). The pin's icon is `label-secondary` when off and `accent` when on, like a lit toolbar button; its tooltip says what it does ("Keep open in chats without artifacts" / "Pinned: stays open in chats without artifacts"). The first 40px are left clear for the window controls when the panel is docked, as AppLayout describes.
2. **Version switcher:** a pill, "Version 3 of 3 ▾", opening an inline list (newest first, each with its time and a one-line note of who changed it). Choosing an older version shows it read-only with a line "Viewing version 2. Back to latest". The panel never restores a version by itself (restore is not on the action list).
3. **View switch:** a segmented control, **Rendered | Source | Changes**. Rendered is the default.
   - *Rendered:* Markdown drawn like the chat (`message` text, headings, lists, tables); code with the syntax colours (`syntax-*`) on `surface-code`; anything else as plain text in the mono face.
   - *Source:* the exact text in the mono face, with line numbers in `label-tertiary`; selectable.
   - *Changes:* a line diff against the previous version (the first version has nothing to compare, so the segment is disabled). Added lines sit on `status-success` at 14%, removed lines on `status-error` at 14% with the text struck through; both carry a `+` or `−` mark in the gutter, so colour is never the only cue. Unchanged runs longer than six lines fold into "N unchanged lines", keeping two lines of context beside each change.
4. **Action row** (icon buttons with tooltips, under the view switch): **Copy** (the whole artifact; the icon turns to a check for a second), **Save as file** (a save dialog with a name and extension taken from the type), **Open in default app** (writes a temporary copy and opens it with Windows' default app for that type; disabled for types Windows has no app for), and **Ask Jarvis to edit it** (puts "Change the artifact “<title>”: " in the composer, focuses it, and does not send).
5. **Empty state:** the panel stays closed until there is something to show. Opened by hand with nothing in it, it shows one line, "Artifacts Jarvis makes appear here."

**Opening:** the panel opens by itself the first time a chat produces an artifact and then stays as the user left it; the toolbar button opens it when closed. Choosing a chat with no artifacts closes it, unless it is pinned (the pin is remembered between launches); opened by hand in such a chat, it stays open on the empty line. When several artifacts exist, a compact list above the header (title and type per row, the newest first) selects between them; with one, it is hidden.

**Whose artifacts:** the open chat's own, in both spaces: a Workspace chat does not show the artifacts its project's other chats made, and Freeform (which has no project) shows the thread's. The list follows every chat switch.

**Widths:** 380px by default, 320px at least, never more than the window leaves the chat 360px. Where the window cannot dock it, it floats over the chat as AppLayout describes.

**Backend:** nothing new. Versions come from `GET /artifacts/{id}/versions` and `.../versions/{n}`; the diff is computed in the app.

_Static rendition: the preview is CSS; the real panel is XAML. Icons render only where Segoe Fluent Icons is installed (Windows 11)._

_Built 2026-11-07 (PLAN 4.35), seen working on device 2026-11-08. The pin was added 2026-11-08 (build-verified, not yet seen on device)._
