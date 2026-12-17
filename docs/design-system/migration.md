# Migration from version 1

How each value the app uses today maps to version 2. This is the checklist for moving the system into `App.xaml` resources and the shared C# palette.

## Colour

| Today | Where | Becomes |
| --- | --- | --- |
| `#FFFFFF`, `WhiteSmoke` | titles, user text, tool rows | `label` |
| `#F3F7FC` | assistant markdown | `label` |
| `#E2E8F0`, `#CBD5E1`, `LightGray` | tool names, detail rows | `label` |
| `#94A3B8`, `Gray`, `SlateGray` | headers, captions, system text | `label-secondary` |
| `#64748B` | caps labels, metadata | `label-secondary` (the 3.8:1 failure goes away) |
| `#141721` | slab tint, session rest | `glass-tint` |
| `#334155` | user avatar | `surface-avatar` |
| `#05070B` @ 78% | code blocks | `surface-code` |
| `#06B6D4`, `Cyan` | links, wordmark, notice, mic on, caret | `accent` / `accent-text` |
| `#0891B2` | user bubble, active session | `accent-fill` (bubble) / `fill-secondary` + `accent` icon (active row) |
| `#67E8F9` | inline code | `accent-text` |
| `#0A84FF` (Vector3 in controls) | accent button, puck, slider | `accent` / `accent-fill` |
| `#34C759` | toggle on | `toggle-on` |
| `#E9E9EB` | toggle off, slider rail | `toggle-off` / `fill-primary` |
| `#10B981`, `MediumSeaGreen` | success, governor ok | `status-success` |
| `#FBBF24`, `#F59E0B`, `Orange`, `Gold` | running, warning, throttled | `status-warning` |
| `#F43F5E`, `#F87171`, `OrangeRed` | error, critical, offline | `status-error` |
| `#86EFAC` · `#FDBA74` · `#C084FC` | syntax | `syntax-string` · `syntax-number` · `syntax-keyword` |
| white @ 6–8% | table header, tool rows | `fill-tertiary` |
| white @ 12–16% | rules, borders | `separator` |
| black @ 40% | sheet scrim | `scrim` |

## Type

| Today | Becomes |
| --- | --- |
| 24/600 caps + 0.36em ("JARVIS") | mark + `large-title` "Jarvis" |
| 22 · 19 · 17 · 15 markdown headings | `title-1` · `title-2` · `title-3` · `headline` |
| 18/700 sidebar name | mark + `title-3` |
| 18/600 sheet title | `title-2` |
| 14 messages | `message` (15/22) |
| 14/600 glass labels | `button-label` |
| 13/600 awareness, confirmation titles | `headline` |
| 12 rows | `body` (13) |
| 11 captions | `footnote` (12) |
| 11 CAPS labels | `footnote`, sentence case |
| 10 metadata, badges | `data` (numbers) / `caption-emphasis` (badges) |
| 12.5 mono code | `code-block` (13/20) |
| 11 mono arguments | `code-inline` (13) |

## Shape and space

- Radii 8 and 10 → `radius-10`; 12 and 14 → `radius-14` (cards) or `radius-18` (header, composer); 16 and 18 → `radius-18`; 20 and 24 → `radius-26`; 1 → `radius-pill`.
- Padding snaps to the 4px grid: 6 → 4 or 8, 10 → 8 or 12, 14 → 12 or 16, 20 → 16 or 24, 44 → 32.

## Glyphs

☰ → `E700` · 📎 → `E723` · ✕ → `E711` · ✓ → `E73E` · 🖼 → `E91B` · ⚠ → `E7BA` · ▍ caret stays as a text caret, in `accent`.
