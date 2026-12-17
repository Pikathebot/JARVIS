Hud is the Ctrl+Shift+J overlay: a 460 × 108 always-on-top glass card with its own voice session, for talking to Jarvis without opening the main window.

**Consumer provides:** the voice state, the latest caption (what was heard or said), VRAM and GPU readings, and the voice-mode state.

Thick glass, `radius-26`, padding 16 × 12, three columns:

- **Mic:** the presence orb (see Orb) at 52px, tap to talk. Dim (45%) while the voice session is off; at full strength it shows the session state, and it swells with the microphone level.
- **State and caption:** the state in `body-emphasis` ("Offline", "Listening", "Go ahead", "Working", "Speaking"), in `label` while active and `label-secondary` while offline; under it the caption in `footnote` / `label-secondary`, trimmed to one line.
- **Readouts:** "VRAM 84%" and "GPU 31%" in `data`, 6px apart; past their limit they turn the status colour and add the word ("VRAM 91% · high", "GPU 92% · busy"). Then the voice-mode button (`E945` LightningBolt, an icon button): voice mode runs the fast model and Laya instead of the 9B for quick spoken commands; switching shows "Switching to voice mode…" as the caption.

Press anywhere on the card and drag to move it.

_Static rendition: the real HUD is drawn by the D3D11 glass renderer (`Jarvis.Glass`). Icons render only where Segoe Fluent Icons is installed (Windows 11)._
