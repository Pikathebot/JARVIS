IconSet is Jarvis's icon vocabulary: Segoe Fluent Icons glyphs, one per role, replacing the emoji and text glyphs.

**Consumer provides:** a `FontIcon` with `FontFamily="Segoe Fluent Icons"`, the glyph from the table in the style guide, and a size: `icon-16` in rows, `icon-20` in the header and composer, `icon-12` in badges.

Icons take the colour of the text beside them (`label` or `label-secondary`), `accent` when they show a selected or live state, or a status colour inside a badge. One icon per role; don't mix in emoji.

_Static rendition: the real control is drawn by the D3D11 glass renderer (`Jarvis.Glass`), which this page cannot run. Icons render only where Segoe Fluent Icons is installed (Windows 11)._
