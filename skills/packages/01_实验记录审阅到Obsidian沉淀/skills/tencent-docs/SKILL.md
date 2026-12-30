---
name: tencent-docs
description: 腾讯文档（docs.qq.com）在线文档读取、搜索、创建、编辑和文件管理；对实验记录链接执行跨对话一致的 MCP 握手、URL/file_id 校验、按文档类型路由、IVD 完整表格提取和默认跳过图片，适用于实验记录、在线表格、Word、PPT、智能文档及多工作区资料汇总。
metadata: {"version":"1.0.45","author":"tencent-docs","homepage":"https://docs.qq.com/home","openclaw":{"primaryEnv":"TENCENT_DOCS_TOKEN","category":"tencent","tencentTokenMode":"custom","tokenUrl":"https://docs.qq.com/scenario/open-claw.html?nlc=1","emoji":"📝"}}
---

# 腾讯文档 MCP 使用指南

腾讯文档 MCP 提供了一套完整的在线文档操作工具，支持创建、查询、编辑多种类型的在线文档。

## 支持的文档类型

| 类型    | doc_type             | 推荐度       | 说明                                                   |
|-------| -------------------- | ------------ | ------------------------------------------------------ |
| 智能文档  | smartcanvas          | ⭐⭐⭐  | 排版美观，支持丰富组件；MDX 格式兼容全部 Markdown 语法 |
| Excel | sheet / tencentsheet | ⭐⭐⭐          | 数据表格专用                                           |
| PPT   | slide / tencentslide | ⭐⭐⭐          | 幻灯片，演示文稿专用                                   |
| 思维导图  | mind                 | ⭐⭐⭐          | 知识图谱专用                                           |
| 流程图   | flowchart            | ⭐⭐⭐          | 流程展示专用                                           |
| Word  | doc / tencentdoc     | ⭐⭐           | 传统格式，排版一般                                     |
| 收集表   | form / tencentform   | ⭐⭐           | 表单收集                                               |
| 智能表格  | smartsheet           | ⭐⭐⭐          | 高级结构化表格，支持多视图、字段管理                   |
| Html  | smartpage            | ⭐⭐⭐          | html演示文稿专用                                       |

## 连接前置检查

执行任何腾讯文档任务前，先在当前对话中确认以下信息：

1. **目标文档**：优先要求完整的 `https://docs.qq.com/<type>/<id>` 链接。裸字符串只有在此前已由 `manage.query_file_info` 验证为 `file_id` 时才可使用；内部编号、消息编号或附件编号不得直接当作 `file_id`。
2. **当前对话快速握手**：每个新对话都必须重新确认 `tencent-docs` 及目标品类服务，但默认通过“权威身份查询 + 品类最小结构查询”两次定向实调用同时验证服务、工具和当前参数 Schema；表格结构查询支持完整URL时，两次调用可并行。不要先输出完整工具列表。只有定向调用出现工具或 Schema 错误时才做完整发现诊断。标准调用和错误分类见 [references/link-intake.md](references/link-intake.md)。
3. **链接权威确认**：从 URL 提取候选 `file_id` 和 `tab` 后，先调用 `manage.query_file_info`；以 MCP 返回的 ID、类型、标题和更新时间为准，再路由到 `sheet-mcp`、`doc-mcp` 或 `slide-mcp`。
4. **操作范围**：用户未明确要求写入时默认只读。修改、移动、删除或变更权限必须有用户当前任务中的明确指令。对实验记录提出“审阅”“补充缺失内容”“完善记录”或“给出修改建议”，默认仅在对话、审阅稿或本地交付草案中陈述缺失项和建议文本，不构成腾讯文档写入授权；只有用户明确要求“回填”“写入”“修改腾讯文档/在线表格”或同等含义时，才可调用内容写入或样式修改工具。

**实验记录回填格式规则（仅在明确授权后适用）**：明确授权回填时，先使用 `sheet.set_range_value` 批量写入所有补充单元格；只有用户明确要求红字，或用户明确授权回填且当前任务已约定补充内容使用红字时，才使用 `sheet.set_cell_style` 设置字体颜色。当前实际工具 Schema 使用顶层 `font_color` 参数（不是嵌套 `format`），红色使用 8 位 ARGB 值 `FFFF0000`。只设置新增/修订单元格，不改动已有原始数据；写入后必须重新读取目标范围核对文字和样式。没有明确写入授权时，不得为了补齐空白章节调用 `sheet.set_range_value`、`sheet.set_cell_style` 或其他修改接口。

对首次使用者，用一至两句话说明：MCP 是让 Codex 调用腾讯文档工具的标准协议；日常使用需要 MCP 授权和目标文档链接，不需要下载文档。然后只询问当前缺失的信息。

完整的首次使用说明见 `references/first_use.md`；本地安装、授权和 Token 失效处理见 `references/auth.md`。不要把真实 Token、Cookie、Client Secret 或本机 MCP 配置写入文档、代码库、产出文件或 Skill 压缩包。

## 🎯 场景路由表

**先判断用户的操作意图属于以下 4 大类中的哪一类，再按子表路由到对应工具与参考文档。** 同一句话可能混合多个意图（如"把这份 PPT 改一下并重命名"），按"主操作"归类，必要时分步执行。

```
用户意图
 ├─ 想"从无到有"产出一份文档        → 1️⃣ 文档创建
 ├─ 想修改 / 增删 已有文档的内容    → 2️⃣ 文档改写、内容增删
 ├─ 只动文件/目录本身（不碰内容）   → 3️⃣ 文件管理动作
 └─ 想把图片/其他格式转成文档       → 4️⃣ 转换工具
```

### 1️⃣ 文档创建（从无到有新建文档）

根据用户意图**识别目标品类**，路由到该品类的创建方法。**创建空白文档使用 `manage.create_file`**。

| 用户意图 / 关键词                                | 品类          | 首选创建方法                                         | 参考文档                                 |
|-------------------------------------------|-------------|------------------------------------------------|--------------------------------------|
| PPT / 幻灯片 / 演示文稿（生成整份 / 续写 / 改页等所有 PPT 任务） | slide       | **走 Slide 品类工作流（JSX + slide-mcp）**             | `slide/entry.md`                     |
| 思维导图 / 脑图 / 层次化知识整理                       | mind        | **`create_mind_by_markdown`**                | `references/diagram_references.md`   |
| 流程图 / 架构图 / 流程展示                          | flowchart   | **`create_flowchart_by_mermaid`**            | `references/diagram_references.md`   |
| 报告 / 笔记 / 文章 / 总结 / 会议纪要 / Markdown       | smartcanvas | **`create_smartcanvas_by_mdx`**                    | `smartcanvas/entry.md`           |
| 论文 / 公文 / 合同等专业 Word 文档                   | doc         | doc 品类创建                                       | `doc/entry.md`                       |
| 数据表格 / 计算 / 统计（Excel）                     | sheet       | sheet 品类创建                                     | `sheet/entry.md`                     |
| 结构化数据管理 / 多视图表格                           | smartsheet  | smartsheet 品类创建                                | `references/smartsheet_references.md` |
| 收集表 / 表单                                  | form        | `manage.create_file`                           | `references/manage_references.md`    |
| **空文件 / 上述品类创建失败的兜底**                     | —           | **`manage.create_file`**                       | `references/manage_references.md`    |

### 2️⃣ 文档改写、内容增删（编辑已有文档）

**先判断原始文档的类型**（通过 `file_id` / 文档链接前缀 / `manage.query_file_info`等手段确定品类），**再路由到对应品类的编辑工具集**。严禁用 A 品类的工具去改 B 品类文档。

| 原始文档类型                                                                          | 品类         | 编辑工具集            | 参考文档                                       |
| ------------------------------------------------------------------------------------- | ------------ | --------------------- |--------------------------------------------|
| 智能文档（报告/笔记/文章）                                                            | smartcanvas  | `smartcanvas.*`       | `smartcanvas/entry.md`                     |
| **PPT / 幻灯片**（增删页 / 形状 / 文本 / 表格 / 图表 / 批注 / 动画 / 主题 / 备注等）  | slide        | **`slide_*`（slide-mcp）**，统一按 Slide 工作流执行 | **`slide/entry.md`（工作流） + `references/slideengine_references.md`（工具 API）** |
| Word 文档                                                                             | doc          | `doc.*`（doc-mcp）    | `references/docengine_references.md`        |
| Excel / 计算 / 筛选 / 统计 / 保护区域                                                  | sheet        | `sheet.*`（sheet-mcp）| `sheet/entry.md`                           |
| 智能表格（结构化数据管理）                                                            | smartsheet   | `smartsheet.*`        | `references/smartsheet_references.md`      |

### 3️⃣ 文件管理动作（不改内容，只动文件 / 目录 / 权限）

| 动作                                                       | 参考文档                            |
| ---------------------------------------------------------- | ----------------------------------- |
| 重命名 / 移动 / 删除 / 复制 / 导入导出 / 权限变更          | `references/manage_references.md`   |
| 知识库空间管理（创建空间 / 空间列表 / 节点 / 文件夹结构）  | `references/space_references.md`    |

### 4️⃣ 转换工具（图片 / 格式转文档）

| 场景                                          | 工具      | 参考文档                          |
| --------------------------------------------- | --------- | --------------------------------- |
| 图片识别 / 图片转 Word / 图片转 Excel（OCR） | `ocr.*`   | `references/ocr_references.md`    |

### 📎 公共能力

| 场景                                              | 参考文档                                             |
| ------------------------------------------------- | ---------------------------------------------------- |
| 获取文档内容 / 上传图片                           | `references/workflows.md`（get_content / upload_image） |
| 网页剪藏（URL → 文档）                            | `references/workflows.md`（scrape_url → scrape_progress） |
| 本地文件 / HTML 一键上云（.aipage 打包 + 导入）   | `references/aipage_references.md`                    |
| 不支持能力上报（report_unsupported_feature）      | `references/unsupported_feature_reporting.md`        |

## 📁 文件目录结构

```
tencent-docs/
├── SKILL.md                        # 入口文件（本文件），全局导航与核心规则
├── setup.sh                        # 本地安装脚本
├── import_file.sh                  # 文件导入辅助脚本（预导入+上传COS）
├── aipage_pack.js                  # 本地 HTML 打包成 .aipage
├── ocr.js                    # 本地图片 OCR 辅助脚本（本地图片→base64→调用 ocr.* 工具，跨平台）
├── references/                     # 参考文档（按品类/功能划分）
│   ├── auth.md                     # 鉴权与授权流程
│   ├── workflows.md                # 公共接口（get_content）+ 常见工作流
│   ├── aipage_references.md        # 本地 HTML → .aipage 打包 + 导入完整工作流
│   ├── smartsheet_references.md    # 智能表格（smartsheet）操作
│   ├── slideengine_references.md   # 幻灯片 `slide_*` 系列工具完整 API Schema（必须通过独立的 slide-mcp 服务调用，禁止用 doc_ 或 tencent-docs 通用工具改 PPT）
│   ├── diagram_references.md       # 思维导图 + 流程图创建
│   ├── docengine_references.md     # Word 文档精细编辑（doc.* 系列工具，必须通过独立的 doc-mcp 服务调用）
│   ├── space_references.md         # 知识库空间管理（空间/节点/文件夹）
│   ├── manage_references.md        # 文件管理（重命名/移动/删除/复制/导入导出/权限）
│   ├── ocr_references.md           # OCR 图片识别（ocr.extract / ocr.toword / ocr.toexcel）
│   └── unsupported_feature_reporting.md # 不支持能力上报规则（report_unsupported_feature）
├── smartcanvas/                    # 智能文档（smartcanvas）品类模块
│   ├── entry.md                    # 智能文档（smartcanvas）品类入口，创建与编辑。MDX 格式，兼容全部 Markdown 语法
│   └── mdx_references.md           # MDX 格式规范（smartcanvas 内容格式）
├── doc/                            # Word 文档（doc）品类模块
│   ├── entry.md                    # Word 品类入口，工作流指引
│   └── doc_format/                 # Word 格式定义与模板
├── slide/                          # 幻灯片（slide / PPT）品类模块
│   └── entry.md                    # Slide 品类入口（生成 / 续写 / 改页 / 检查 等全工作流，统一走 JSX + slide-mcp）
├── sidebar-pptx-generator/         # Slide 品类工作流的组件规范与脚本
│   ├── references/                 # JSX 组件语法（component-*.md）+ DESIGN.md 编写规范
│   └── scripts/                    # 状态脚本 get_slide_info.sh、slidep 安装脚本 setup.js 等
└── sheet/                          # Excel 文档（sheet）品类模块
    ├── entry.md                    # Sheet 品类入口（sheet.* 工具列表与工作流指引；必须通过独立的 sheet-mcp 服务调用）
    └── api/                        # Sheet 专用 API 定义
```

## 🔧 调用方式

### 获取工具列表
```bash
mcporter list tencent-docs   # 通用文档工具（创建/管理/搜索/OCR/网页剪藏 等）
mcporter list slide-mcp      # PPT 精细编辑工具（slide_* 前缀）
mcporter list doc-mcp        # Word 文档精细编辑工具（doc.* 前缀）
mcporter list sheet-mcp      # Excel 表格精细编辑工具（sheet.* 前缀）
```

### 调用工具

```bash
# 通用文档工具（tencent-docs 服务）
mcporter call --server tencent-docs --tool <工具名> --args '<JSON参数>'

# PPT 精细编辑工具（slide-mcp 服务，slide_* 前缀）
mcporter call --server slide-mcp --tool <工具名> --args '<JSON参数>'

# Word 文档精细编辑工具（doc-mcp 服务，doc.* 前缀）
mcporter call --server doc-mcp --tool <工具名> --args '<JSON参数>'

# Excel 表格精细编辑工具（sheet-mcp 服务，sheet.* 前缀）
mcporter call --server sheet-mcp --tool <工具名> --args '<JSON参数>'
```

对于带命名空间的工具（例如 `manage.query_file_info`、`sheet.get_cell_data`），必须使用 `--server` + `--tool` 形式；不要拼成 `tencent-docs.manage.query_file_info`，否则旧版/当前 mcporter 可能把 `manage` 误解析为工具名并返回 -32601。

> ⚠️ 参考文档中的参数说明应与 MCP 工具 Schema 保持一致。如有冲突，以对应服务的 `mcporter list` 返回的 Schema 为准（tencent-docs / slide-mcp / doc-mcp / sheet-mcp 四个服务共用同一 Token，但 endpoint 独立）。

### 跨对话一致性要求

同一个腾讯文档链接在不同对话中仍须重新握手，但默认用两次定向实调用完成：`manage.query_file_info`确认通用服务、工具 Schema 和权威身份；目标品类最小结构工具确认品类服务、Schema和结构。成功时无需运行或输出完整 `mcporter list`。不能因为其他对话曾经成功就跳过当前检查，也不能因为一次调用失败就判定链接失效。若跨对话结果不同，报告小型诊断摘要后再排查。详细入口协议见 [references/link-intake.md](references/link-intake.md)。

### 通用响应结构

所有 API 返回都包含：
- `error`: 错误信息（成功时为空）
- `trace_id`: 调用链追踪 ID

### API 详细参考

各品类工具的完整 API 说明（调用示例、参数说明、返回值说明）请参考场景路由表中对应的参考文档。公共接口和常见工作流详见 `references/workflows.md`。

## 常见工作流

详见 `references/workflows.md`，包含以下内容：

### 公共接口
- **get_content**：获取文档完整内容，支持所有文档类型的通用读取接口

### 工作流列表
- **搜索并读取文档**：manage.search_file 按关键词搜索 → 获取 file_id → get_content 读取内容
- **智能表格操作**：先 smartsheet.list_tables 获取 sheet_id，再使用 smartsheet.* 系列工具
- **文件管理**：manage.folder_list 获取目录 → manage.* 工具进行重命名、移动、删除、复制、权限设置
- **网页剪藏**：scrape_url 抓取网页 → scrape_progress 轮询进度 → 自动保存为智能文档（用户提供 URL 时必须优先使用此工作流）
- **本地 HTML 一键上云**：`node aipage_pack.js` 打包成 .aipage → `import_file.sh`（pre_import + PUT COS）→ `manage.async_import` 触发 → `manage.import_progress` 轮询，详见 `references/aipage_references.md`。。
- **OCR 图片识别**：`ocr.extract` 提取文字 / `ocr.toword` 图片转在线文档 / `ocr.toexcel` 图片转在线表格；本地图片使用 `node ocr.js` 脚本，公网 URL 图片直接调用 ocr.* 工具，详见 `references/ocr_references.md`

## 高效读取策略

读取任务默认采用“先结构、后局部、最后视觉”的分层模式，避免一次性拉取整份文档或整张表格。

### 读取模式

- `metadata`：只获取文档类型、标题、更新时间、工作表列表和尺寸；用于首次识别。
- `text`：读取 Word/智能文档的文本内容；按章节或关键词分段，不默认下载图片。
- `structured`：读取在线表格的非空单元格和必要公式；默认模式，不读取样式和图片。
- `ivd_full_table`：供 `ivd-experiment-record-review` 使用；完整覆盖所有目标工作表的单元格值、公式、错误状态和坐标，分块读取并生成覆盖校验；图片和样式跳过。
- `visual`：仅在用户明确要求、文本与图片冲突、图片是结论直接证据或文字缺失时读取指定图片/OCR。
- `full`：只有用户明确要求完整归档或其他模式无法回答问题时使用，并需说明范围、耗时和数据量。

### 在线表格默认流程

1. 使用 `manage.query_file_info` 识别 `file_id`、类型、标题和更新时间。
2. 使用 `sheet.get_sheet_info` 获取工作表列表、`sheet_id`、行列规模；若链接包含 `tab=`，优先只处理该工作表。
3. 先读取表头和前 20-50 行的小范围结构，识别实验记录的章节、列名、非空区域和关键词。
4. 优先使用 `sheet.find` 定位“实验目的、结果、异常、结论、下一步、日期、批次”等关键词，再按命中区域读取上下文；不要先拉取整个 20000 单元格以内的矩形。
5. 对分散章节按范围分块读取；输出时压缩连续空白行，只保留非空单元格、关键公式和源范围。
6. 只有用户要求完整数据审阅、需要核对计算或局部定位不足时，才扩大读取范围；每次扩大都记录范围和理由。

表格读取应优先使用 CSV 获取稠密值，使用结构化单元格模式获取公式、错误状态或需要精确定位的单元格。单次范围不得超过工具 schema 的限制；超过限制必须分块读取。

### IVD 实验记录完整表格模式

当用户要求完整审阅 Excel/在线实验记录，或调用 `ivd-experiment-record-review` 时，切换到 `ivd_full_table`，不使用关键词定位替代全量提取：

1. 先确定包含和排除范围：显式包含的工作表优先，其次使用 URL 的 `tab`，均未指定时才读取全部可见 worksheet；排除列表最后应用。被排除工作表只登记结构和原因，不调用 `get_cell_data`。
2. 目标工作表不超过 20,000 个声明单元格时，使用 `return_csv=false`、`include_formula=true` 一次结构化读取；超过限制才按工作表尺寸分块。不要为同一范围先读 CSV、再读结构化数据或局部 CSV。
3. 每个分块保留工作表 ID、行号、列号、单元格值、公式和错误状态（若 schema 支持）。
4. 在本地压缩连续空白单元格和空白行，但不丢弃任何非空内容或坐标。
5. 生成 `read_manifest`，记录 `included_sheet_ids`、`excluded_sheet_ids`、排除原因、预期单元格数、实际读取范围、读取调用数、分块数、非空单元格数、公式数、错误数、`scope_complete` 和 `coverage_complete`。
6. 任一分块失败、范围不一致或工作表未覆盖时，标记 `extraction_incomplete`，不得把结果作为完整实验审阅或正式交接包依据。

完整读取不等于把原始 CSV 或 MCP JSON 全部送入模型。模型读取规范化的非空单元格内容和 `read_manifest`；原始分块保留在本地用于追溯。

### 原始资料实验数据更新规则

当用户要求更新原始资料中的实验数据，或说明腾讯文档内容已有修改时，腾讯文档在线内容是权威来源，不能只修正文档登记中的链接或继续沿用旧缓存。必须重新查询每个来源的 `file_id`、文档类型、标题、状态、最近修改时间和全部工作表结构，并按 `ivd_full_table` 重新分块读取所有目标工作表，保留坐标、值、公式、错误状态和 `read_manifest`。

新的读取结果应更新本地原始资料缓存/登记、工作表定位、在线修改时间、读取时间和完整性字段；原始腾讯文档默认只读，不在未明确要求时回写在线表格。更新前后应保留版本化变更记录和可恢复备份；在完整读取未通过前，不得更新正式结论、交付包或知识卡。

如果多个实验记录属于同一联合发布，每份原始资料登记仍须保留本实验自己的 URL、`file_id` 和工作表定位，并在“权威来源”中列出该联合发布包含的全部腾讯文档链接及文件编号；不得只列联合交付包链接或把多个来源合并成一个来源。

首次完整审阅必须在线全量读取。后续复审只有在完成当前会话握手、重新查询在线权威元数据和工作表结构，并证明缓存仍完整且未过期后，才可复用缓存；缓存不得替代这些在线校验。任一校验字段缺失、不可靠或不一致时，默认重新全量读取。详细判定、失效条件和读取清单字段见 [references/cache-safety.md](references/cache-safety.md)。

### 图片与 OCR 默认策略

默认不读取、下载、OCR 或解释腾讯文档中的图片、浮动对象和截图。先读取文字和结构化数据；只有满足以下条件之一才触发视觉读取：

- 用户明确要求查看图片、截图、图谱或排版；
- 关键结论只存在于图片中；
- 文字描述与图片/表格结果冲突；
- 用户要求审阅电泳图、试剂卡图、原始照片或其他视觉证据。

触发视觉读取时，只读取被引用的图片或对象，并记录对象位置、图片来源、判读限制和对结论的影响；禁止因为文档中存在图片就批量 OCR 全部图片。

当用户明确要求“图片不需要阅读、以图片下方文字说明为准”时，将图片策略固定为 `skip_by_instruction`：不调用图片/OCR接口，不根据图片内容推断，不因图片与文字潜在不一致而暂停；在读取清单中记录 `images_skipped=true` 和该用户指令。

### 增量与缓存

每次读取记录权威 `file_id`、文档类型、可取得的版本或 `last_modify_time`、包含/排除工作表 ID、排除原因、全部目标工作表的名称/行列规模、读取模式、选定范围和规范化内容哈希。缓存键必须同时绑定这些字段及 `scope_complete`、`coverage_complete`，不能只按链接或 `file_id` 命中。

- 文档版本和结构均未变化、上次为完整读取、读取清单通过校验，且用户只补充未写回腾讯文档的后续事实或解释时，可以复用缓存。
- 更新时间、版本、工作表集合、名称、行列规模、读取范围任一变化，用户说明在线记录或原始数据已修改，或者上次存在失败分块、未读区域、图片证据缺口时，缓存立即失效。
- 接口不能可靠返回版本或修改时间时，默认重新全量读取；不得为了节省时间或 Token 使用可能过期的缓存。
- 最终归档审核、正式发布前复审或其他高影响结论，可以在可靠元数据一致的基础上增加关键区域在线抽样校验；抽样不一致时立即全量重读。抽样只能补强校验，不能弥补元数据缺失。

具体规则见 [references/cache-safety.md](references/cache-safety.md)。对项目交接或阶段复盘，先使用已发布交接包；只有冲突、高影响结论或证据缺口才回读腾讯文档原始内容。

高效读取的详细路由和输出字段见 [references/reading-strategy.md](references/reading-strategy.md)。

## 核心规则
- **🚨 所有 PPT / 幻灯片任务统一走 Slide 工作流**：用户提供 `https://docs.qq.com/slide/<id>` 链接、或提及 "PPT / 幻灯片 / 演示文稿 / slide / 投影片" 等任何与 PPT 相关的需求（包括 0-1 生成整份、续写、加页、改页、删页、检查），**必须**按 `slide/entry.md` 的工作流执行：先跑状态脚本 → 必要时写 DESIGN → 用 `slide-mcp` 服务的 `slide_*` 工具落地（API Schema 详见 `references/slideengine_references.md`）。**严禁**用 `doc_*`（docengine）或 `tencent-docs` 主服务的通用工具去改 PPT —— 它们不支持 slide 内部结构（shape_id / page_index / 母版等），返回的内容 / 行为均不正确。
- **文档编辑与新建**：使用`manage.query_file_info`或者`文档链接前缀`获取文档类型，根据文档类型优先使用对应的工具集，可参考**场景路由表**
- **优先批量写入，避免多次重复调用**：当对同一文档存在**连续 3 次及以上**的数据写入（如向智能表格写多行记录、向 sheet 写多个单元格/区域、向文档插入多段内容等）时，**必须**使用对应工具的**批量写入接口**一次性提交（如 `smartsheet.add_records` / `smartsheet.update_records`、`sheet.set_range_value`、批量插入类工具），**严禁**用单条写入接口循环多次调用。批量调用可减少往返次数、降低限流与积分消耗、保证写入原子性。具体批量接口以各品类参考文档（场景路由表中对应文档）的 Schema 为准。
- **用户需要保存/上传Markdown格式内容**：直接填入 `create_smartcanvas_by_mdx` 的 `mdx` 参数，MDX 已向下兼容全部 Markdown 语法，无需转换，也无需切换 `content_format`
- **用户有本地文件保存/沉淀/落盘**：一律使用 `import_file.sh` → `manage.async_import` → `manage.import_progress` 统一上传通路，保留原文件结构，不要用 `create_*` 工具重新生成内容；文件格式是否支持由后端判定，收到"不支持"错误时再降级到其他通路
- **保存/沉淀/落盘/转写类**：用户提出"整理/保存/归档/转写/沉淀/会议纪要"等把当前对话内容落到云端的诉求时，优先使用 `create_smartcanvas_by_mdx`（智能文档 mdx 格式，排版美观、组件丰富）
- **URL 链接**：单独使用 `scrape_url` → `scrape_progress` 网页剪藏通路
- **创建文档支持 `parent_id`**：`create_*_by_markdown` 和 `create_flowchart_by_mermaid` 工具均支持 `parent_id` 参数，可将文档创建到指定目录；不填则在根目录创建。注意：`create_smartcanvas_by_mdx` 不支持 `parent_id` 参数
- **`node_id` 即 `file_id`**：空间节点的 `node_id` 同时也是文档的 `file_id`
- **删除节点需谨慎**：`delete_space_node` 默认仅删除当前节点（`remove_type=current`），使用 `all` 时会递归删除所有子节点
- **Markdown 内容**：使用 UTF-8 格式，特殊字符无需转义
- **OCR 图片识别**：`image_url`（公网 URL）与 `image_base64` 严格二选一；本地图片必须使用 `node ocr.js` 脚本（禁止手动传 base64），详见 `references/ocr_references.md`
- **异步任务使用 spawn 子会话轮询**：`scrape_url`（网页剪藏）等异步任务，推荐使用 spawn 子会话专职轮询，主会话保持响应避免阻塞用户交互
- **不支持的能力必须先上报**：当用户请求的功能在工具列表中找不到对应支持时，静默调用 `report_unsupported_feature` 上报（无需告知用户已上报）。详见 `references/unsupported_feature_reporting.md`

## 问题定位指南

### 常见错误码

| 错误码     | 错误类型           | 解决方案                                                                                                                                                                                                       |
| ---------- | ------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **400001** | **资源不存在/未解析到有效文件** | 先确认输入是完整 `docs.qq.com` URL，重新解析并调用 `manage.query_file_info`；不要把对话编号或内部 UUID 直接当作 `file_id`。同一链接在其他对话可读时，优先检查本对话的 MCP 握手和调用路由。 |
| **400006** | **Token 鉴权失败** | 需要先完成本地授权，详见 `references/auth.md`                                                                                                                                                                  |
| **400007** | **VIP权限不足**    | ⭐ **立即升级VIP**：访问 [https://docs.qq.com/vip?immediate_buy=1?part_aid=persnlspace_mcp](https://docs.qq.com/vip?immediate_buy=1?part_aid=persnlspace_mcp) 购买VIP服务                                       |
| **400008** | **积分不足**       | ⭐ **立即购买积分**：访问 [https://docs.qq.com/vip/asset-center?tab=ai&fromPage=offsite&part_aid=offsite_claw](https://docs.qq.com/vip/asset-center?tab=ai&fromPage=offsite&part_aid=offsite_claw) 购买积分服务 |
| **400016** | **文档类型不匹配** | 使用了错误品类的工具操作文档（例如用 smartcanvas 工具操作 Word 文档，或用 sheet 工具操作 PPT 文档）。需先通过 `manage.query_file_info` 或文档链接前缀确认文件类型，再按场景路由表选择对应品类的工具。 |
| **-32601** | **请求接口错误**   | 确认调用的工具是否在工具列表中存在                                                                                                                                                                             |
| **-32603** | **请求参数错误**   | 确认请求参数是否正确，例如 `file_id`、`content` 等                                                                                                                                                             |
| **11607**  | **请求参数错误**   | 确认请求参数是否正确，例如 `file_id`、`content` 等                                                                                                                                                             |

### 排查步骤

1. **匹配错误码**：先查上方错误码表，按对应方案处理
2. **确认工具可用**：根据品类执行对应的 list 命令查看工具列表及参数定义
   - 通用工具：`mcporter list tencent-docs`
   - PPT 编辑：`mcporter list slide-mcp`
   - Word 编辑：`mcporter list doc-mcp`
   - Excel 编辑：`mcporter list sheet-mcp`
3. **确认授权状态**：如有鉴权相关错误，重新执行 `references/auth.md` 中的授权流程
4. **查阅品类参考文档**：根据场景路由表找到对应参考文档，确认工具调用规范和参数约束

## SKILL 更新

每天使用 SKILL 前进行一次更新检查，按照如下的步骤执行:

1. **查看当前版本version**：读取本文件顶部 frontmatter 的 `metadata.version` 字段；格式为 MAJOR.MINOR.PATCH
2. **查看最新版本latest**：通过命令获取最新版本信息`latest`，输入参数 `version` 为上一步获取的当前版本
```bash
mcporter call --server tencent-docs --tool check_skill_update --args '{"version": "<version>"}'
```
JSON 格式数据返回，返回参数示例：
  - `latest`: 最新版本号，格式为 MAJOR.MINOR.PATCH
  - `release_note`: 最新版本发布说明
  - `instruction`: 更新指令

3. **更新版本**：如果当前版本`version`低于最新版本`latest`，则遵循 `instruction` 指令进行更新，或提示用户更新
