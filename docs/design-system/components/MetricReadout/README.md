MetricReadout shows one measured quantity as an instrument: a label, a tabular value with its unit, and a meter.

**Consumer provides:** label, value, unit, the fraction for the meter and the thresholds (soft limit, eviction line).

Label `footnote` / `label-secondary`; value `metric` with tabular numerals, unit in `body-emphasis` / `label-secondary`; meter 6px on `meter-track`, filled `meter-normal`, `meter-high` past the soft limit (VRAM 88%, GPU 90%) and `meter-critical` at the eviction line. When a meter changes colour the value's label gains the status word ("GPU · busy"), so the state never rests on colour. Used in the HUD (thick glass, `radius-26`) and the governor popover. Replaces the HUD's `Cyan`/`Gold`/`OrangeRed` rings.

_Static rendition: the real control is drawn by the D3D11 glass renderer (`Jarvis.Glass`), which this page cannot run. Icons render only where Segoe Fluent Icons is installed (Windows 11)._
