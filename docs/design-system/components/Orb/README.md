Orb is Jarvis's presence: a small arc-reactor-and-plasma mark that is calm at rest and comes alive when Jarvis is working, plus a matching glow line on the composer edge.

**Consumer provides:** the presence state (`idle`, `thinking`, `tool`, `speaking`), the size (`large` on the HUD, `small` about 28px elsewhere) and the accent (`accent`, the user's Cyan or Amber).

Structure, outside in (as built in XAML, `PresenceOrb`): a soft glow disc behind at 20 to 50% opacity; a one-shot ripple ring; an outer ring of two arcs; an inner ring of two shorter arcs turning the opposite way; a solid core disc; a small centre point in `on-accent`. Everything else is `accent` (the brush the theme recolours in place, so an accent or theme switch needs no rebuild). The mockup's conic plasma swirl and blurred glow have no compositor-friendly XAML equivalent; the swirl is the counter-rotating arcs, and the glow is a flat low-opacity disc.

| State | Source in the client | Motion |
| --- | --- | --- |
| idle | no turn running | 7 s breathe (scale 1 to 1.06), rings turn slowly, no ripple |
| thinking | `reasoning` events | 1.8 s cycle, rings faster, a ripple ring leaves every cycle |
| tool | a tool step is running | rings turn the opposite way and faster than thinking, ripple every 1.2 s |
| speaking | answer text streaming, or the voice session speaking | 0.9 s uneven pulse (1.14, 0.97, 1.2), glow brighter |

The state is derived from the streaming message and the voice session (`Presence.For` in `Jarvis.Core`), not from events, so every way a turn ends (done, error, Stop, a confirmation card that ends the stream without done) lands on Idle at once. A voice reply being thought or spoken wins over the chat turn.

**Glow line:** a 1px `accent` border on the composer capsule. At rest it is faint (35%); while Jarvis works it breathes between 35% and 95%, quicker the busier the state (0.9 s thinking, 0.6 s tool, 0.45 s speaking).

**Placement:** small (28px) beside the name in the sidebar header, replacing the logo there (the logo stays in the tray and as the message avatar). Large (52px) on the HUD, where it is the mic button: dim while offline, and the voice session's state (listening and "go ahead" are idle, working is thinking, speaking is speaking) drives it. Not in the message list.

**Performance rule:** idle and state animation run on the compositor (XAML or Composition animations). Never drive them through the glass renderer's per-frame path: per-frame glass costs about 70% GPU and the governor evicts the model when outside GPU work appears. Honour Jarvis's own **Reduce motion** setting (Settings, Appearance; off by default): with it on, show the static orb with a state-coloured glow and no motion. It does not follow Windows "Animation effects", which is often off on a performance-tuned machine and would leave the orb permanently still. The tool look is held for at least 1.2 s, because most tools finish faster than the eye can register a change. Conic gradients and CSS blur have no direct XAML equivalent; the build step is a translation (rotating gradient brushes or pre-rendered strips), not a copy.

_Static rendition: the preview is CSS; the real orb is XAML/Composition._
