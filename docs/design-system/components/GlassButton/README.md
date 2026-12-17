GlassButton is a capsule of clear glass with a label drawn on the glass; it brightens and lifts when pressed.

**Consumer provides:** `Text` or a Segoe Fluent glyph (icon-only buttons are circles); `IsAccent` for the one primary action in a view; a `Click` handler; a height of `control-36` (header, sheet close) or `control-44` (a sheet's primary action).

Clear: `glass-clear-tint`, `shadow-control-rest`, `button-label` in `label`. Accent: tints `glass-accent-tint` toward `accent-fill`, label in `on-accent` (4.7:1). Pressed: `glass-press-wash`, scale 1.06, `shadow-control-lift`. Labels keep `space-16` from each end and ellipsise beyond that. Focus: a 2px `focus-ring`. High contrast: 1px `outline` rim, no shadow.

Springs: press 630/20, release 284/15, hover 260/22.

_Static rendition: the real control is drawn by the D3D11 glass renderer (`Jarvis.Glass`), which this page cannot run. Icons render only where Segoe Fluent Icons is installed (Windows 11)._
