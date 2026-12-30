# 项目交接包规范

交接包是实验工作区向项目总控工作区提交的结构化接口，不等同于正式阶段结论。每个审阅版本必须保留，不得覆盖历史版本。

## 状态

- `draft`：当前分析草稿，不进入项目汇总。
- `candidate`：候选交接包，可供阶段复盘参考，但不能作为生效路线依据。
- `published`：用户确认后发布，允许进入当前阶段汇总。
- `superseded`：被后续版本替代，保留用于追溯。
- `retracted`：因事实校正或源数据问题撤回，不得继续引用。

## 必填字段

```yaml
package_id: HO-<workspace>-<record>-r<revision>
status: draft | candidate | published | superseded | retracted
supersedes: null | <package_id>
project_id:
workspace_id:
stage_id:
review_id:
data_cutoff: YYYY-MM-DD
source_refs: []
evidence_items: []
conclusions: []
route_impact: []
open_risks: []
next_experiments: []
published_by: null | user_confirmed
published_at: null | ISO-8601
```

## 内容边界

- `evidence_items` 只写观察、计算和可定位的直接证据，并标注证据等级和限制。
- `conclusions` 必须区分支持继续开发、已验证、未验证和不能下的结论。
- `route_impact` 只能写候选影响，不得自行把主线、备线或路线状态改为生效状态。
- `source_refs` 必须能定位到原始文件、工作表/单元格、页码、图号或段落。
- 长篇解释放在人读的 `handoff.md`；结构化文件只保留可汇总字段，避免复制整篇实验报告。

## 发布规则

审阅结束时询问是否发布交接包。局部检查、尚未定稿的重复审阅默认不发布；形成稳定结论、关闭风险、影响路线或用户要求纳入阶段复盘时，才进入 `candidate` 或 `published` 流程。

项目汇总默认只读取每个工作区最新的 `published` 版本。遇到冲突、用户事实校正、路线切换或正式性能判断时，必须回读对应交接包和原始记录。

## 最小 JSON 示例

```json
{
  "package_id": "HO-ASSAY-003-r03",
  "status": "published",
  "supersedes": "HO-ASSAY-003-r02",
  "project_id": "P001",
  "workspace_id": "assay-development",
  "stage_id": "PH-02",
  "review_id": "REV-2026-014",
  "data_cutoff": "2026-08-11",
  "source_refs": [],
  "evidence_items": [],
  "conclusions": [],
  "route_impact": [],
  "open_risks": [],
  "next_experiments": [],
  "published_by": "user_confirmed",
  "published_at": "2026-08-11T16:00:00+08:00"
}
```

`evidence-index.json` 只登记 `package_id`、状态、版本、工作区、阶段、截止日期和文件路径；不要把所有交接包正文重复写入索引。

## 完整表格读取来源字段

当交接包来自腾讯文档或 Excel 完整读取模式时，增加以下字段：

```yaml
source_read_mode: ivd_full_table
source_manifest: read-manifest.json
coverage_complete: true
images_skipped: true
images_skip_reason: user_instruction
normalized_content: normalized-content.jsonl
```

`coverage_complete` 为 `false` 或缺失时，交接包只能为 `draft`/`candidate`，不得发布为当前阶段的正式素材。
