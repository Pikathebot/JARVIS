# Version 1 audit

What the extraction of the shipped app found (master@e22dbb6); version 2 answers it, and the migration section maps each value. File references are in `desktop-winui/`.

## No single source of truth

- `Jarvis.App/App.xaml` merges only `XamlControlsResources`. There are **no** app brushes, text styles or spacing resources: every value is a literal, repeated per element (`#94A3B8` 22×, `#64748B` 22×, `FontSize="11"` 43×).
- The same colour is written three ways: XAML hex (`#06B6D4`), `Color.FromArgb(255, 6, 182, 212)` in C#, and a `Vector3(0.039, 0.518, 1.0)` in the glass controls.
- `Jarvis.GlassLab` keeps its own copies of the controls and their material constants, so every material fix is made twice.

## Palette drift

- **Two accents:** Tailwind cyan in XAML chrome vs iOS system blue (`#0A84FF`) in `GlassButton`, `GlassSegmented`, `GlassSlider`; iOS green (`#34C759`) in `GlassToggle`.
- **Two status palettes:** `ToolStepCard` / `Converters.cs` use Tailwind emerald / amber / rose; the right-panel step list and governor pill in `MainWindow.xaml.cs` use WinUI named colours (`MediumSeaGreen`, `Orange`, `OrangeRed`). The HUD uses `Cyan`, `SlateGray`, `Gold`, `Orange`, `OrangeRed`.
- Two error reds (`#F43F5E`, `#F87171`) and two ambers (`#FBBF24`, `#F59E0B`) with no rule between them.
- Code-behind rows use `WhiteSmoke`, `Gray`, `LightGray` instead of the slate text ramp.

## Type drift

- Eleven sizes in chrome (9, 10, 11, 12, 12.5, 13, 14, 18, 24 plus markdown 15/17/19/22) and no line-height anywhere.
- Glass labels are DirectWrite `Segoe UI Variable Text`; XAML inherits the WinUI default. Close, but not declared as one family.

## Spacing and radius drift

- 21 distinct `Padding` values (`8,6`, `8,2`, `8,4`, `10,2`, `10,7`, `14,10`…); eight `Spacing` values (2, 4, 6, 8, 10, 12, 14, 16).
- Ten corner radii (1, 8, 10, 12, 14, 16, 18, 20, 24, pill).

## Accessibility

- `text-faint` (`#64748B`) is 3.8:1 even on the darkest glass tint, used for 10–11px labels.
- Contrast is only ever measured against the tint; over a bright desktop, lightly-tinted panels (0.2) will read lower still.
- Status is mostly colour + word (good), but the governor pill and HUD rings rely on colour alone.

## Missing

- No logo or app icon (template placeholders in `Jarvis.App/Assets`).
- No icon set; emoji stand-ins.
- No light theme, no high-contrast theme.

