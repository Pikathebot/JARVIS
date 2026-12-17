GlassTextField is a capsule of regular glass around a borderless WinUI TextBox: the composer, and every field in a sheet.

**Consumer provides:** `Text` (through the inner `Input`), `Placeholder`, `AcceptsReturn` for multiline (it grows up to `InputMaxHeight`); leading and trailing icon buttons for the composer.

Height `control-44`, text in `message`, placeholder in `placeholder`, label above in `footnote` / `label-secondary`. The composer is attach (`E723`) · field · mic (`E720`) · send (`E724`) in a 32px `accent-fill` circle, which turns into stop (`E71A`) while Jarvis is generating. Focus: a 2px `focus-ring`.

_Static rendition: the real control is drawn by the D3D11 glass renderer (`Jarvis.Glass`), which this page cannot run. Icons render only where Segoe Fluent Icons is installed (Windows 11)._
