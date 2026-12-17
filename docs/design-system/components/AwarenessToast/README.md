AwarenessToast is how anything Jarvis says unprompted appears: a small card in the bottom-right stack, the same thing it may also say aloud.

**Consumer provides:** the observation (severity, title, detail) and a dismiss handler. Every unprompted remark goes through the awareness channel (`AwarenessMonitor.emit`), which decides when to speak; the toast only shows what arrives.

A 320px stack, cards `space-8` apart, newest at the bottom, floating over the chat's bottom-right corner: the transcript does not make room for it, so a card can cover the last line until it is dismissed (2026-11-07). Each card: `radius-14`, padding 12 × 10, a 1px border and a 14% fill in the severity's colour **over a solid `glass-tint` base** (XAML cannot blur what is behind it, so a translucent fill let chat text show through and the card was unreadable over a message), then a 16px icon, the title in `headline`, the detail in `footnote` / `label-secondary` (both wrap), and a 12px dismiss cross (`E711`) in `label-secondary`.

| Severity | Colour | Icon |
| --- | --- | --- |
| Critical | `status-error` | `EA39` ErrorBadge |
| Warning | `status-warning` | `E7BA` Warning |
| Notice | `status-info` | `E946` Info |
| Info | `status-neutral` | `E946` Info |

Above the stack, a "Dismiss all (3)" link in `footnote` / `label-secondary` when more than one card is showing. Titles are short noun phrases ("Model downgraded"); the detail says what happened and what Jarvis did about it, with the measured number where there is one.

**In code** the link reads "dismiss all (3)" in lower case; sentence case is the rule.

_Static rendition. Icons render only where Segoe Fluent Icons is installed (Windows 11)._
