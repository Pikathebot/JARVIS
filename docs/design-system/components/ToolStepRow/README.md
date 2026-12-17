ToolStepRow is one tool call in Jarvis's reply: a single line that says what ran and how it went, opening to the arguments and the result.

**Consumer provides:** the tool step (name, a short summary of what it did, status, arguments, result) and, for `look_at_screen`, the screenshot.

A 30px button, up to 480px wide, `radius-10`, `fill-tertiary`, padding 10 × 0, `space-8` between its parts: a 14px status icon, the label in `footnote` (trimmed), the status word in `footnote`, and a 10px chevron in `label-secondary` (`E76C` closed, `E70D` open).

- **The label says what it did** for tools whose one argument says it: "Searching: …" then "Searched: liquid glass shaders", "Read: example.com/article", "Looked up: …", "Looked at the screen". Other tools show their name ("launch_app"); the arguments are one tap away.
- **Project search (2026-11-07):** in a project chat, a turn whose search found passages starts with a finished row "Searched project files: 4 passages" (no arguments); opened, its Result lists one line per passage, "PlayerController.cs L120-168 · Update", and "2 more left out (over the budget)" when some were dropped. Live only: a reloaded chat shows the answer without it. The same data is in the ContextLine popover.
- **Status:** "Running" `status-warning` with `E895`, "Done" `status-success` with `E73E`, "Failed" `status-error` with `EA39`. The word always comes with the icon and colour.
- **Open:** "Arguments" and "Result" labels in `footnote` / `label-secondary`, each over selectable `data` text, padding 10 × 4.
- **Screenshot:** `look_at_screen` adds the picture under the row (up to 320 × 180, `radius-10`); clicking it opens the full image.

Rows stack 2px apart above the answer text, inside the assistant column, in the order the turn ran them, with a Thinking line before each step its thinking led to (see Thinking).

_Static rendition. Icons render only where Segoe Fluent Icons is installed (Windows 11)._
