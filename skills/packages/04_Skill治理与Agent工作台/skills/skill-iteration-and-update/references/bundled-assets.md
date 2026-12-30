# Skill 配套模板与标准资产

## 适用范围

当 Skill 的输出或验收依赖固定模板、schema、词库、标准库或黄金答案时，这些内容是工作流程的配套资产。普通 Skill 文案更新且不存在此类依赖时，无需制造资产清单。

## 迭代流程

1. 在干净基线和暂存版本分别生成资产清单，记录相对路径或获准的库外标识、资产类型、版本、SHA-256。
2. 比对新增、删除、哈希变化和库外路径不可读项。对每个变化写明 `synchronized`、`compatible`、`unchanged` 或 `retired`，附理由和审核状态。变化没有处置决定、验证与批准时，视为迭代未完成。
3. 模板/schema 随 Skill 做结构与行为回归。词库/标准答案单独验证内容与黄金案例，需记录审核批准。外部库使用本地路径和哈希引用，不复制到通用 Skill、Git 或日志正文。
4. 将资产前后版本、哈希、差异处置、回归结果、批准和各仓提交写入该迭代同一 `git-record.json` 的 `companion_assets`。不把处于候选或未验证的资产标成已发布。
5. 差异确认包含 Skill 规则和配套资产的成组结果。任何必需项缺记录或未裁决时暂停应用，或明确保留候选并令 `release_ready=false`。

清单可通过 `scripts/build_asset_manifest.py --skill <目录> --output <文件> [--external <配置JSON>]` 生成。配套资产差异可通过 `scripts/build_asset_manifest.py --compare <基线JSON> <候选JSON> --decisions <处置JSON>` 核验。处置状态不会自动批准内容。

外部配置示例：

```json
{"assets":[{"id":"project-gold","kind":"gold-standard","path":"本地标准库/标准答案.json","version":"1.0"}]}
```

处置文件示例：

```json
{"assets":{"project-gold":{"decision":"compatible","rationale":"样例语义和接口未变","reviewed":true,"validated":true,"approved":true}}}
```

## 日志字段

每项 `companion_assets` 至少包括 `id`、`kind`、`location`、`baseline_version`、`candidate_version`、`baseline_sha256`、`candidate_sha256`、`decision`、`rationale`、`reviewed`、`validated`、`approved` 和关联 `commits`。如本次确认不更新，也记录 `unchanged` 及核对依据。基线和候选哈希相同不能代替确认外部资产仍适用。
