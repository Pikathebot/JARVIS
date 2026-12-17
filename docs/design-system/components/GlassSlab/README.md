GlassSlab is the pane of liquid glass every surface in Jarvis is made of: sidebar, header, messages, composer, bubbles, sheets, popover and HUD.

**Consumer provides:** the XAML content (it paints above the glass); a material (regular for panels, thick for sheets, the popover and the HUD); `SlabCornerRadius` (`radius-18` for panels and bubbles, `radius-26` for sheets and the HUD); `Layer` from `GlassLayers`, never a bare integer.

Material by theme: regular `glass-regular-tint` (light `glass-light-regular-tint`, high contrast `glass-hc-regular-tint`) over `glass-regular-frost`; thick `glass-thick-tint` (light and high contrast likewise) over `glass-thick-frost`. `shadow-panel`; in high contrast, no shadow and a 1px `outline` rim. Content padding `space-16` (sheets `space-24`). Rows inside inset by 8 take `radius-10`: concentric corners.

**Adaptive glass:** every slab raises its tint to hold `glass-adaptive-contrast` against the desktop under it. Set `Adaptive="Flip"` on the header, composer, HUD, awareness toasts and popover so they also switch between dark and light appearance (`glass-flip-to-light`, `glass-flip-to-dark`, `glass-flip-dwell`). Leave reading areas (sidebar, messages, right panel, sheets) on the default `Adaptive="Tint"`. High contrast never flips. The property name is proposed; it doesn't exist in the code yet.

**Don't** put glass controls inside a Popup, Flyout or ContentDialog; they render invisible. **Don't** overlap two shapes on the same layer.

_Static rendition: the real control is drawn by the D3D11 glass renderer (`Jarvis.Glass`), which this page cannot run. Icons render only where Segoe Fluent Icons is installed (Windows 11)._
