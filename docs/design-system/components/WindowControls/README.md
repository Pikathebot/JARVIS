WindowControls are the traffic-light window buttons: three 14px dots in place of the system caption buttons, in Windows order (minimize, maximize, close) at the right of the caption row.

**Consumer provides:** the window. Each dot's 23×28px cell is registered as that window's Minimize, Maximize or Close non-client region, so Windows still does the work: clicks, maximize / restore, Snap layouts on the maximize dot, and close-to-tray through the window's Closing handler.

- **At rest:** plain dots in `window-minimize`, `window-maximize`, `window-close`.
- **Hovering any of them** shows all three glyphs in `window-control-glyph`: a minus, two arrows pointing out (in when maximized, for restore), a cross, each 1.25px with round caps.
- **Pressed:** the dot darkens under a black disc at 22%.
- **Another window in front:** all three turn `window-control-inactive`; colour comes back under the pointer.
- **High contrast:** the glyphs always show and each dot gets a 1px `outline` ring, so they are told apart by shape and not only by hue.

The caption row (48px) drags the window everywhere except over its controls and these dots. The HUD and Settings windows carry the same control.

_Static rendition. The real dots are XAML on the caption row._
