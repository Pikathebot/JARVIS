GlassSegmented is a capsule track with a glass puck that slides between options and can be dragged.

**Consumer provides:** `Items` as a pipe-separated string (`"Workspace|Freeform"`), `SelectedIndex` (two-way), `Orientation` (vertical lists use `RowHeight`, default 36).

Track `control-36` of regular glass. The puck is accent glass (`glass-accent-tint` toward `accent-fill`), inset 3, with the selected label in `on-accent` and the others in `label-secondary`, all in `button-label`. Springs 600/30; a drag starts at 4 DIP, a tap stays within 6 DIP.

_Static rendition: the real control is drawn by the D3D11 glass renderer (`Jarvis.Glass`), which this page cannot run. Icons render only where Segoe Fluent Icons is installed (Windows 11)._
