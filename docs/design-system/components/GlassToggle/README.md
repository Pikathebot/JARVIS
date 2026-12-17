GlassToggle is the iOS 26 switch: an opaque capsule track with a white thumb that turns into a refracting lens while held.

**Consumer provides:** `IsOn` (two-way) and a `footnote` caption in `label-secondary` to its left; `SwitchScale` (header toggles run at 0.875, giving a 28px track).

Track `toggle-on` / `toggle-off`, thumb `thumb` with `shadow-thumb`. In dark and light the off track sits close to the glass, as on iOS, so the thumb position carries the state. In high contrast the track adds the `outline`. While held the thumb lifts ×1.35 (×1.65 mid-flip), goes nearly transparent and stretches along its travel.

_Static rendition: the real control is drawn by the D3D11 glass renderer (`Jarvis.Glass`), which this page cannot run. Icons render only where Segoe Fluent Icons is installed (Windows 11)._
