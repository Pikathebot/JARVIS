MemoryLine is the line Jarvis leaves in the chat when it remembers or forgets something, with Undo, so a memory never changes unnoticed.

**Consumer provides:** the verb ("Remembered" or "Forgot"), the fact, its short id and an undo handler.

A row up to 560px wide, `space-8` between parts: a 16px icon in `label-secondary` (`E718` Pin for remembered, `E74D` Delete for forgotten), "Remembered: prefers short answers" in `footnote` / `label-secondary`, and an "Undo" link in `accent-text`. Undo on a remembered fact moves it to the bin; on a forgotten one it restores it. After undo the line says what happened ("Removed (kept in the bin): …" or "Restored: …") and the link goes. An edit to an existing fact reads "Updated memory: …" and has no Undo. Off-the-record chats never write memories, so they show no MemoryLine.

_Static rendition. Icons render only where Segoe Fluent Icons is installed (Windows 11)._
