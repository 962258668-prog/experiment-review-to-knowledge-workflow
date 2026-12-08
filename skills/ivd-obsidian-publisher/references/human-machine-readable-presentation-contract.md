# IVD Obsidian 人机双层呈现合同

## 适用范围

本合同用于生成、迁移、发布或校验项目 Vault 中 `02_原始资料_raw`、`03_交付包_handoff`、`04_知识资产`、`05_阶段管理` 和 `06_索引与日志` 的 Markdown。候选、正式、被替代、撤回和历史归档均执行相同的展示规则，但格式迁移不得改变其证据等级、批准状态或是否生效。

变更集、索引、日志、阶段快照和联合审阅按自身文档类型保留原结构；不得为了统一外观而补成知识卡或交付包结构。

## 机器层不得改变

人类可读性调整不得改写以下机器事实：

- 稳定 ID 及其字段，包括 `source_id`、`package_id`、`card_id`、`decision_id`、`action_id`、`roadmap_id`、`report_id`、`change_id`、`change_set_id`、`review_id`、`joint_review_id` 和 `design_input_id`；
- `type`、`card_type`、YAML 字段名、英文状态枚举、版本关系和生效标记；
- `file_id`、URL、工作表/范围、哈希、实验日期、证据等级、批准人、批准时间和批准范围；
- 已批准知识卡的科学正文、实验观察、计算、结论和适用边界。

`source_refs`、`related_*` 等 YAML 关系字段继续保存既有稳定值。不得把中文说明塞入稳定 ID，也不得用显示别名替换机器字段。需要增加展示信息时，使用正文、索引列、`title`、`status_label`、`card_type_label` 或兼容的展示字段。

## 可读字段标签

面向研发人员的 Markdown、HTML、表格和审阅稿以中文为主要语言。正文中的字段名、嵌套对象标题、列表标签和表格列名统一写成“中文含义（英文代码）”，例如 `读取范围（range）`、`非空单元格数（non_empty_cells）`、`实验目的（purpose）`。英文代码只作为括号内的机器标识；不得在可读正文中单独显示裸 `range`、`purpose`、`platform` 或 `non_empty_cells`。YAML frontmatter、JSON 和程序接口保留原英文机器字段，不适用本条的显示替换规则。

## 类型显示

| 显示前缀 | 中文类型 | 机器识别依据 |
|---|---|---|
| `RAW` | 原始实验记录 | `type: raw-source` / `source_id` |
| `SRC` | 外部知识来源 | `type: knowledge-source` / `source_id` |
| `HND` | 实验交付包 | `type: handoff` / `package_id`；既有 `HANDOFF-...` ID 不改名 |
| `OBS` | 现象卡 | `card_type: OBS` |
| `ISS` | 开放问题卡 | `card_type: ISS` |
| `FND` | 证据结论卡 | `card_type: FND` |
| `RULE` | 经验规则卡 | `card_type: RULE` |
| `REF` | 外部知识卡 | `card_type: REF` |
| `DEC` | 决策记录 | `type: decision-record` / `decision_id` |
| `ACT` | 决策后实验行动 | `type: decision-action` / `action_id` |
| `RM` | 阶段路线图 | `type: roadmap` / `roadmap_id` |
| `STG` | 阶段汇报 | `type: stage-report` / `report_id` |
| `CHG` | 变更记录 | `type: project-input-change`、`change-record`、`change-set`、`framework-change-set` 或 `structure-change-set` / `change_id` |
| `JR` | 联合审阅 | `type: joint-review` / `review_id` 或 `joint_review_id` |
| `DIR` | 设计输入基线 | `type: design-input-baseline` / `design_input_id` |

已有其他正式类型沿用其既有稳定前缀并补充中文类型，不凭空创造或改写 ID。`04_知识资产/变更集` 的全部文档都执行双层展示，但不强制物理改名：保留原 `type`、`change_set_id` / `change_id`、状态、正文结构和既有文件名。真正的 knowledge/business/format/publish 等 change set 使用 `display_name` 和 H1 `CHG｜变更记录：一句话描述`；知识卡版本快照沿用其 OBS/ISS/FND/RULE/REF 卡型；未批准且无稳定类型的草案使用 `知识卡审阅草案：一句话描述`，不臆造稳定 ID 或类型代码。每份 04 变更集文档的 `aliases` 保留当前及全部历史 basename；存在稳定 ID 时同时包含该 ID。正文关系和索引链接使用与上述 `display_name` 一致的中文显示。

## 正文 Wikilink

所有正文中的项目内部来源、关联、反向链接和追加实验链接统一写成：

```text
[[稳定目标|TYPE｜中文类型：一句话描述]]
```

- `稳定目标` 是当前可解析的规范 note target，可以是唯一稳定文件名或 Vault 相对路径；不包含显示文字，不依赖易变标题。
- `TYPE` 使用上表前缀；它是展示前缀，不要求与稳定 ID 的字面前缀完全相同。
- `中文类型` 使用上表中文名。
- `一句话描述` 优先采用经确认的标题或核心结论，必须非空、可独立理解，不新增来源中没有的事实。
- 正文关系行先写中文关系名，例如“来源交付包”“关联证据结论”“反向关联行动”“追加实验”，再写链接；禁止只展示卡号、裸英文路径或无别名的裸 Wikilink。
- YAML frontmatter 和代码块中的机器值不适用正文别名规则，也不得被格式化脚本误改。

示例：

```markdown
- 来源交付包：[[2026-06-18_HND_本批扩增与层析组合条件__HANDOFF-MP-001|HND｜实验交付包：验证本批扩增与层析组合条件]]
- 关联结论：[[FND_当前条件下阳性信号得到重复支持__FND-MP-P1-0001|FND｜证据结论：当前条件下阳性信号得到重复支持]]
- 追加实验：[[ACT_复核跨批重复性__ACT-20260908-MP-001|ACT｜决策后实验行动：复核跨批重复性并按标准判定]]
```

## 文件名与兼容性

- 原始实验记录的规范文件名为 `YYYY-MM-DD_RAW_中文试验记录名称.md`。日期只能取实验记录中的实际实验日期；不得使用读取日、登记日、发布日期、文件修改时间或当前日期。
- 无法从来源确定实际实验日期时，停止该文件的自动改名并写入异常清单，不按编号猜测日期。
- 本 Vault 的交付包规范文件名为 `实验日期_HND_中文标题__原package_id.md`；日期规则与 RAW 相同，`package_id` 原值不得改变。
- 外部知识来源使用 `SRC_中文标题__稳定source_id.md`；不得把外部资料登记误命名为 RAW，也不得把它当作 REF 知识卡。
- 本 Vault 的知识卡和阶段管理对象规范文件名为 `TYPE_中文标题__稳定ID.md`，适用于 OBS、ISS、FND、RULE、REF、DEC、ACT、RM、STG、CHG、JR 和 DIR。中文标题应提取对象最重要且已有依据的内容，不能为了文件名补造结论。
- 同一稳定 ID 存在多个历史状态或版本时，全部保留；为避免文件名冲突，可在稳定 ID 后追加既有 `review_version` 或版本号，例如 `_v0.2`。不得自动合并、去重或选择其中一份覆盖其他版本。
- `current-roadmap.md` 等被脚本按固定路径读取的机器指针/入口文件，以及派生索引、日志、README、模板和 `04_知识资产/变更集` 中的混合审阅文档，保留原路径和文件名，不强制新造类型前缀；其中文标题、正文关系和索引链接仍采用人机双层展示。对应的版本化路线图实体继续使用 `RM_中文标题__稳定ID.md`。新增其他例外前必须有可验证的固定路径消费者或明确的派生/模板属性，不能仅因旧文件名不规范而豁免。
- 每个稳定 ID 组只允许一个 canonical/当前规范入口在 YAML `aliases` 中持有裸稳定 ID；历史版本和被替代实例保留版本限定 alias、当前/历史 basename alias，但不得重复声明裸稳定 ID。任何物理改名还必须追加所有旧 basename、保留已有 aliases、生成“旧路径 -> 新路径”映射，并更新整个 Vault 的引用。无稳定 ID 的派生索引、README 或审阅辅助文档不得为了满足格式而臆造 ID，但仍应保留当前/历史 basename alias。重命名冲突、同 ID 多文件或目标不唯一时停止自动处理。
- Windows 文件名中的保留字符仅在显示标题生成文件名时替换；不得借此改写正文标题或稳定 ID。

## 正文和索引

- 标题、来源、关联、反向链接和追加实验均使用中文说明；类型前缀保留。ACT 显示为“决策后实验行动”，CHG 统一显示为“变更记录”。
- 原始记录“关联产出”、交付包“原始实验记录/关联知识资产/关联行动”、知识卡“来源与关联”、阶段管理对象的来源与推进记录均执行同一链接格式。
- `06_索引与日志` 保留稳定 ID、机器状态和规范 target，同时提供中文类型、中文标题或一句话摘要；索引链接使用同一别名格式。
- 有效资产视图只纳入原有规则允许的状态；候选、被替代、撤回和历史资产可进入对应状态视图，不得因展示迁移重新成为当前有效证据。

## 迁移与校验

批量迁移必须先在备份副本 dry-run，并输出重命名映射、链接映射、异常项和冲突项。正式提交前后至少校验：

1. 文件数量及稳定 ID 多重集合不变；同 ID 的不同状态、版本或路径不得合并。
2. 受保护 YAML 值、URL、`file_id`、哈希和实验日期不变。
3. 每个正文内部 Wikilink 都有规范中文别名，目标可解析且反向关系按文档契约闭合。
4. RAW 文件名日期与 `experiment_date` 一致；缺日期文件保持未改并进入异常报告。
5. 02 至 06 的索引、Dataview 查询、状态视图及历史入口仍可用。
6. 仅展示层发生变化；知识卡科学正文、证据等级和批准状态未变。

