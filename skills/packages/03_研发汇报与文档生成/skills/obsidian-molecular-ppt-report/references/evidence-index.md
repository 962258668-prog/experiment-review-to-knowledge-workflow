# Evidence Index Schema

Maintain one row per original experiment record. Use Markdown, CSV, or a local database according to the project convention.

| Field | Meaning |
|---|---|
| `project` | Detection object or project name |
| `route` | RAA, LAMP, RT-RAA, RT-LAMP, or another method |
| `experiment_date` | Date in the raw experiment record. This drives chronology. |
| `experiment_title` | Original experiment name |
| `tencent_url` | User-facing Tencent Docs hyperlink |
| `file_id` | Matched Tencent/local file identifier |
| `raw_registration` | Obsidian raw-record path or ID |
| `handoff_package` | Obsidian delivery/handoff package path or ID |
| `knowledge_cards` | FND/OBS/ISS/RULE/REF IDs |
| `status` | Published, approved, registered, supporting, or unresolved |
| `key_observations` | Data and direct observations only |
| `interpretation` | Calculation or bounded interpretation |
| `boundary` | What the evidence cannot establish |
| `slide_use` | Method, result, risk, next step, or evidence page |

Recommended source-page row format:

`日期 | 实验名称 | 原始登记/交付包 | 知识卡 | 腾讯链接 | 证据边界`

Keep source matching separate from interpretation. If a URL has no local match, mark it unresolved and do not invent a package or card.
