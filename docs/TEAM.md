# Team & role assignments

Declared per the Congress guide (§13.2): every role is explicitly owned by a named member. One person may hold more than one role.

| Team role (guide §13.2) | Member | Contribution on AuraGuard |
| --- | --- | --- |
| Team Leader / Coordinator | Abu Sayed | Vision, milestones, hardware + deployment decisions |
| Business Analyst / Data Scientist | Abu Sayed | Classifier design, simulator physics, evaluation metrics, KPI definition |
| UI/UX / Frontend Developer | Abu Sayed | Dashboard design, accessibility, Bangla dashboard chrome |
| Backend / Data Engineer | Abu Sayed | FastAPI gateway, SQLite, MCP server, serial pipelines |
| Presentation / Communication Lead | Abu Sayed | Pitch video, documentation, demo storytelling |

The guide allows one person to hold more than one role. This repository names only Abu Sayed, so the empty `_ [assign] _` cells are filled with him rather than with invented teammates. Replace a row when another member's name is known.

Composition notes (guide §13.3): the team includes at least one female participant (declared in the submission). An NRB/diaspora member is being invited for architecture review; until then, global-standards alignment is covered by the published docs and open-source review.

## Localization plan (Bangla)

Delivered: dashboard language toggle (English/বাংলা) covering navigation and all safety-relevant hero/alarm states (`dist/i18n.js`). Physical receiver alarms are language-independent by design (LED + buzzer patterns). Roadmap: Bangla event-history labels, Bangla voice alerts on the room receiver, low-bandwidth dashboard mode.
