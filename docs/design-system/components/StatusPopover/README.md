StatusPopover is what the status pill opens: the loaded model and its state, VRAM and GPU meters, the Governor and Game mode switches, which model answers, and Load model / Free VRAM / Models….

**Consumer provides:** the model name and slot detail, the status (icon, word, colour), VRAM and GPU readings, the Governor and Game mode states, the Auto | Main | Fast choice and the fast model's name.

Thick glass (`glass-thick-tint`, `glass-thick-frost`), 320px wide, `radius-18`, `space-16` padding, on `layer-popover`, under the pill. Light dismiss: any press outside it closes it.

- **Head:** a status icon, the model name in `headline` (trimmed), the status word in `footnote` in the status colour ("Running", "Loading", "Game mode", "Offline"); the slot detail under it in `footnote` / `label-secondary`.
- **Meters:** "VRAM" and "GPU" as `footnote` labels with `data` values, each over a 6px meter on `meter-track`: `meter-normal`, `meter-high` past the soft limit (VRAM 88%, GPU 90%), `meter-critical` at the eviction line.
- **Switch rows,** each above a `separator` with `space-12` gap: the name in `body`, a wrapped `footnote` / `label-secondary` caption, and a GlassToggle at `SwitchScale` 0.75. Governor: "Unloads the model when another app needs the GPU". Game mode: "Turn on before a game starts: unloads the model and keeps it unloaded".
- **Answer with:** a GlassSegmented `Auto | Main | Fast` with a caption that says what the choice does ("Quick turns run on the loaded model, thinking off") and the fast model's name.
- **Actions:** GlassButtons in two rows, `space-8` apart: "Load model" and "Free VRAM" side by side, each half the width, and "Models…" across the full width beneath. Three abreast cut every label short in the 288px inside the popover. **Load model** starts the chat model now without sending anything; the press reads "Loading…" (the pill shows the load), "Loaded" if something already serves, or "Not now" with the reason as its tooltip (Game mode, voice mode, a busy PC), then returns to its label. The composer does the same on its own: the first keystroke, or a mic tap, starts the load in the background, so the model is mostly ready when the message goes.

When Game mode is on, the pill reads "Game mode" with `status-info`, and the switch shows on. The Governor switch turned off means "ignore load": chat keeps working and nothing is unloaded for other apps.

_Static rendition: the real popover is drawn by the D3D11 glass renderer (`Jarvis.Glass`). Icons render only where Segoe Fluent Icons is installed (Windows 11)._
