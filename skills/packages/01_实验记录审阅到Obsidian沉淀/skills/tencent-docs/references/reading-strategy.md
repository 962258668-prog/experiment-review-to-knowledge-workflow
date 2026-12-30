# 腾讯文档高效读取策略

## 目标

在不降低结论可追溯性的前提下，减少不必要的 MCP 往返、空白单元格和图片内容进入上下文。该策略适用于 IVD 实验记录、阶段复盘和项目交接包读取。

## 读取结果契约

每次读取至少形成一个简短的 \`read_manifest\`：

\`\`\`yaml
source_url:
file_id:
file_type:
title:
last_modify_time:
read_mode: metadata | text | structured | ivd_full_table | visual | full
mcp_server:
server_status:
tool_called:
trace_id:
selected_sheets:
selected_ranges:
keywords:
images_skipped: true | false
image_reasons:
unread_regions:
\`\`\`

不要把完整 \`read_manifest\` 原样复制进最终实验报告；它用于交接包和审计索引。

## 表格读取算法

### A. 首次识别

1. 先按 [link-intake.md](link-intake.md) 完成当前对话的 MCP 服务状态和工具 Schema 握手。
2. 从完整链接解析 \`file_id\` 和可选的 \`tab\` 参数；裸字符串只有在此前已验证为 \`file_id\` 时可用。
3. 调用 \`manage.query_file_info\`，确认文档类型、标题、更新时间和最终 \`file_id\`；腾讯文档链接不得改走 \`scrape_url\`。
4. 调用 \`sheet.get_sheet_info\`，获取工作表 ID、名称和行列规模。
5. 若 URL 指定 \`tab\`，只选中对应工作表；无法匹配时报告映射缺口，不扫描所有工作表替代。
6. 若用户明确指定包含或排除工作表，先形成 \`included_sheet_ids\`、\`excluded_sheet_ids\` 和 \`exclusion_reason\`；排除工作表只能登记结构，禁止调用内容读取工具。

### B. 结构定位

先读取小范围表头/前段（通常 20-50 行、必要列），根据内容密度调整范围。随后使用 \`sheet.find\` 搜索章节或字段关键词。实验记录优先关键词：

- 实验名称、实验时间、目的、背景、原理
- 材料、批号、模板、引物、体系、对照、重复
- 实验结果、数据、图、异常、结论、下一步
- 样本、浓度、稀释、计算、判定标准、接受标准

搜索命中后，按命中单元格上下文读取，而不是从第 1 行到最后一行完整拉取。

### C. 范围读取

- 稠密数值区域：优先 \`return_csv=true\`。
- 公式、错误状态、精确定位：使用结构化单元格返回，并设置 \`include_formula=true\`（若 schema 支持）。
- 大区域：按章节或固定行块分割；每块记录范围。
- 空白行：在摘要和交接包中压缩，不逐行复述。
- 图片和浮动对象：默认只登记存在与否，不读取内容。
- IVD 完整审阅中，目标工作表低于 20,000 个声明单元格时，一次结构化读取该表，设置 \`return_csv=false\`、\`include_formula=true\`（若 Schema 支持）；不得先读 CSV 再重复读结构化数据，也不得为同一目标范围再读一段局部 CSV。

### D. 何时完整读取

仅在以下情况进行 \`full\` 读取：

- 用户明确要求审阅整张表；
- 需要确认跨章节计算、公式引用或数据完整性；
- 关键词定位无法覆盖用户问题；
- 阶段复盘发现交接包与原始记录存在冲突。

完整读取也要分块，并在输出中说明读取范围、块数和未读取对象。

## 图片触发规则

默认跳过图片、截图、图谱、浮动对象和 OCR。触发视觉读取前，先说明触发原因和目标对象。

允许触发的最小条件：

1. 用户明确指定图片/图谱/排版；
2. 关键结论仅由图片承载；
3. 文字与图片结果冲突；
4. 需要核对电泳、试剂卡、原始照片或仪器截图。

视觉读取只处理指定对象，不批量读取整份文档图片。输出必须区分：

- 图片直接观察；
- 与文字描述的一致性；
- 图片质量和映射限制；
- 对当前结论的支持、削弱或不影响。

## 速度和 token 控制

- 优先一次批量读取一个有明确边界的范围，避免单元格循环调用。
- 对同一文档保留规范化内容、原始分块和读取清单；只有按 [cache-safety.md](cache-safety.md) 完成在线元数据及结构校验并确认缓存有效后，才不重复读取。
- 先输出结构摘要，再根据用户问题读取局部证据。
- 不把 MCP 原始 JSON、空白 CSV 和完整工具描述复制进最终回答。
- 只有用户要求或项目交接需要时，才生成完整的 JSON/Markdown 读取索引。

## IVD 完整表格模式

当任务属于 IVD 实验记录审阅时，使用 `read_mode: ivd_full_table`。该模式的目标是完整覆盖表格内容，而不是只读取与当前问题相关的关键词区域。

- 覆盖所有用户指定的工作表；若用户给出排除项，排除项不做内容读取并在清单登记原因。未指定范围时才覆盖 MCP 返回的全部工作表，包括隐藏工作表（如接口可见）。
- 读取值、公式、错误状态和单元格坐标；不读取图片和样式。
- 按工作表尺寸分块，单块不超过 MCP schema 的单次单元格限制。
- 本地压缩空白网格，但保留每个非空单元格及其坐标。
- 输出 `expected_cells`、`read_cells`、`non_empty_cells`、`formula_cells`、`error_cells`、`read_ranges`、`chunk_count` 和 `coverage_complete`。
- 任何分块失败或覆盖不完整都标记为 `extraction_incomplete`，不可生成完整审阅或正式交接包。

`read_manifest` 至少保留 `included_sheet_ids`、`excluded_sheet_ids`、`exclusion_reason`、`scope_complete`、`selected_ranges` 和 `read_calls`。模型只读取规范化非空单元格和清单，不接收原始 JSON、空白 CSV 或完整工具 Schema。

推荐产物：

```text
raw-chunks/                  # 原始分块，供追溯
normalized-content.jsonl     # 所有非空单元格、坐标和值/公式
read-manifest.json           # 覆盖、更新时间和跳过项
```

不要把原始 CSV、空白网格或 MCP 原始 JSON 重复送入模型；审阅读取 `normalized-content.jsonl` 和 `read-manifest.json`。

重复审阅是否允许复用上述产物，必须执行 [cache-safety.md](cache-safety.md)；首次完整审阅、缓存失效或无法证明在线版本未变化时，仍需重新执行完整读取。
