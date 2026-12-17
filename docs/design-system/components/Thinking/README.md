# Thinking

Thinking is one stretch of the model's reasoning, shown inline in Jarvis's reply where it happened: a quiet line that says what it is doing while it thinks and how long it thought after, opening to the full text.

Consumer provides: the stretch's text as it streams, the narrator's latest few words (optional), whether it is still going, and how long it took.

A turn is told in order, in the assistant column above the answer: thinking, the tool step it led to, thinking again, and so on, then the answer. Each stretch between two tool steps is its own Thinking line. It replaces the inspector's old Reasoning and Activity tabs.

The line. No fill and no border: it reads as a margin note, unlike a ToolStepRow's tertiary-fill row. A 12px lightbulb (E82F) in label-secondary, the label in footnote / label-secondary (trimmed, up to 480px), a 10px chevron in label-tertiary (E76C closed, E70D open), space-8 apart, 3px above and below.

While it thinks the label is the narrator's words with an ellipsis ("Checking the calendar for Friday…"), or "Thinking…" until the first ones arrive, and fades between full and 45% opacity every 0.9 s (ease in-out). It is the only thing in the reply that moves besides the caret; with Reduce Motion it holds still. The narrator is the same model on its second slot, asked every ~3 s for 3 to 7 words on the latest thinking.

Image attachments in WinUI use one expandable line before reasoning when the chat model needs a local description. Use the same icon, type, spacing, chevron and motion settings. Show “Starting the image captioner…” only during startup, then “Reading image 1 of 2 on CPU…” or the GPU equivalent. Omit the count for one image. During handoff show “Image described · Waiting for the chat model…” or the batch count. Expand to see the steps in order. Keep paths, captions and image data out of the status line.

Once the chat model starts, stop the animation and show “Image described” or the number described. Preserve a timeout, unavailable captioner, unreadable image or image limit in the expanded steps. For a single failure, keep the reason on the collapsed line too. Stopping mid-image leaves “Image processing stopped”. A loaded idle captioner shows no activity. This live trace works with thinking Off and stays separate from reasoning text and timing. Direct vision bypasses the captioner.

While a call is being written (its arguments streaming in, tool_draft) the same line says which tool and how much is written, "Writing write_file · 12,400 characters…", updated as the text arrives, and breathes the same way. The narrator does not overwrite it. A call with no thinking before it opens a line of its own. It ends when the ToolStepRow appears. A call that carries a whole file can take minutes, and before this the reply showed nothing in that time.

After it settles to "Thought for 6 s" ("a moment" under a second, "1 min 12 s" past a minute). Reopened history has no timing: "Thought process".

Open: the full text in footnote / label-secondary, selectable, wrapped, under a 2px separator rule on the left (5px in, 12px padding), following the stream while it is open. It stays open while the answer streams in under it.

Thinking effort in the composer. The 32px transparent composer button sits to the left of the voice controls and shows the existing lightbulb (E82F), the current level in footnote / label-secondary, and the dropdown chevron (E70D). Activate it to open a native single-choice menu above the button, aligned to its trailing edge. The menu lists Auto, Off, Low and High. The button and checkmark show the selected mode. Auto lets Jarvis choose effort per request. When the backend reports settings, the reply footer lists the distinct thinking levels requested across rounds, for example Thinking Low / Off after a retry. Choose a row directly with the pointer or keyboard. Escape or an outside click dismisses the menu. Each chat starts at High and keeps its choice while Jarvis runs. The main model receives that choice on the next send. Fast and voice turns run with thinking off.

Lines and ToolStepRows stack 2px apart. The HUD shows answers only, so it has no Thinking line.

Phone and iPad (Mobile). The same line at touch sizes: 30px high, touch-footnote, no icon, the chevron in label-tertiary; the open text scrolls after 320px.

_Static rendition. Icons render only where Segoe Fluent Icons is installed (Windows 11)._