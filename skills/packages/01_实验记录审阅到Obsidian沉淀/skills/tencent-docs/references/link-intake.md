# 腾讯文档实验记录链接入口协议

本协议用于保证不同 Codex 对话对同一个 `docs.qq.com` 链接采用一致的识别、握手和读取方式。它不能替代 MCP 服务或文档授权，但可以避免因对话上下文、旧技能缓存或调用语法不同而产生假失败。

## 1. 输入规范

- 优先接受完整 URL：`https://docs.qq.com/<type>/<id>[?tab=<tab_id>]`。
- 只有在上游已经通过 `manage.query_file_info` 验证过时，才把裸字符串当作 `file_id`。
- 类似 `01a0369a-...` 的内部编号、消息编号、附件编号或用户自定义名称，不得直接当作腾讯文档 `file_id`；要求用户提供完整 URL，或明确说明该字符串是已验证的 `file_id`。
- 保留 URL 中的 `tab` 参数。它只是工作表定位信息，不能替代文件 ID。
- 腾讯文档 URL 走 MCP 文档接口，不走网页剪藏 `scrape_url`。

## 2. 每个对话的快速能力握手

每次新对话首次处理链接时都重新执行，但默认使用“两次定向实调用”完成服务状态、工具存在性、当前参数 Schema 和文档身份确认；不要先把整个服务的工具列表输出到模型上下文。

1. 从完整 URL 提取候选文件编号和 `tab`。
2. 使用标准命名空间调用格式，直接调用权威身份查询：

   ```powershell
   mcporter call --server tencent-docs --tool manage.query_file_info --args '{"file_id":"<id>"}'
   ```

   调用成功即同时证明 `tencent-docs` 服务可用、工具存在且当前必填参数被 Schema 接受。
3. 根据链接类型，直接调用对应品类的最小结构查询。表格的 `get_sheet_info` 支持完整 `file_url`，因此在 PowerShell 7 等支持并行执行的环境中，可与第2步并发调用；最终身份仍以 `manage.query_file_info` 返回为准。表格使用：

   ```powershell
   mcporter call --server sheet-mcp --tool get_sheet_info --args '{"file_url":"<完整腾讯表格URL>"}'
   ```

   调用成功即完成 `sheet-mcp` 的服务、工具和参数 Schema 验证，并取得工作表结构。Word/PPT按同样原则调用对应品类的最小只读结构工具。
4. 只输出小型握手摘要：`server_status`、权威 `file_id`、文档类型、标题、修改时间、工作表结构、工具名和 `trace_id`。不得输出 Token、Cookie、完整 MCP 配置或完整工具列表。

只有定向调用返回工具不存在、参数 Schema 不匹配或服务发现错误时，才运行 `mcporter list <server> --json` 并在本地解析，只输出目标工具的存在性和必填参数；禁止把完整 JSON/Schema 回显到对话。完整列表仍无法解释错误时，再进入诊断流程。

禁止把工具写成 `tencent-docs.manage.query_file_info`，也禁止把 `manage` 当成独立工具名。表格内容读取直接走 `sheet-mcp`，不要先尝试通过 `tencent-docs` 通用端点调用 `sheet.get_cell_data`。

## 3. 链接解析与权威确认

1. 从 URL 路径提取候选 `file_id` 和文档类型；不得修改、截断或重新编码 ID。
2. 调用 `manage.query_file_info`，以返回的 `file_id`、`doc_type`、标题和更新时间为权威值。
3. 如果调用失败，先检查输入是否为完整 URL、当前对话的 MCP 状态和工具名称；不要立即把失败解释为文档删除或权限不足。
4. 同一个 URL 在另一个对话可读而本对话失败时，优先标记为“当前对话能力握手/技能版本/调用路由差异”，并输出可复现的非敏感诊断，而不是要求用户重新分享或修改文档。

## 4. 错误分类与停止条件

| 现象 | 首要判断 | 处理 |
|---|---|---|
| 工具未找到、`-32601` | 调用语法或工具列表不一致 | 重新按 `--server` + `--tool` 调用；确认服务工具列表 |
| 服务离线/连接关闭 | 当前对话未完成 MCP 握手 | 停止读取，报告服务状态；不要伪造分析结果 |
| 鉴权错误（如 400006） | 当前进程 Token 未加载或失效 | 按 `auth.md` 引导授权；不索取并回显 Token |
| `Resource Not Exist`（400001） | ID/URL 不是当前调用解析出的有效资源，或当前会话未看到同一资源 | 先回显已解析的 URL 类型和 ID（不含敏感信息），要求完整 URL；只有在完整 URL 已确认且握手正常后，才报告资源状态 |
| 文档类型不匹配（400016） | 路由错误 | 回到 `query_file_info`，按返回类型选择 `sheet-mcp`、`doc-mcp` 或 `slide-mcp` |

任何失败都必须保留 `link_input`、`parsed_file_id`、`parsed_doc_type`、`preflight_status`、`tool_called`、`error_code` 和 `trace_id`（如有）到读取清单，便于在另一个对话复现。不要把失败的占位结果当作实验记录内容。

## 5. 读取交接

链接握手成功后，才进入 `reading-strategy.md` 的 `metadata`、`structured` 或 `ivd_full_table` 模式。实验记录默认跳过图片，但完整覆盖表格单元格、公式、错误状态和坐标。将入口握手信息和 `read_manifest` 一并交给实验审阅技能。

实验表格优先运行 `ivd-experiment-record-review/scripts/read_tencent_experiment.ps1`。该脚本已内置快速握手、权威元数据查询、结构校验、规范化文件哈希复核、可靠缓存判定和按需完整读取；新对话不要在运行该脚本前重复执行完整工具发现。
