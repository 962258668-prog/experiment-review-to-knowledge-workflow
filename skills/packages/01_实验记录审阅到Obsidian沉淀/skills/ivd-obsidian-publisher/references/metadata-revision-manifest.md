# 元数据修订批次清单

元数据修订使用机器可读的 `ivd-metadata-revision-manifest-v1` 清单。清单是本批唯一范围合同，统一入口只读取清单列出的文件，不扫描目录寻找“最新版本”。

```json
{
  "schema": "ivd-metadata-revision-manifest-v1",
  "batch_id": "META-PUBLIC-EXAMPLE-001",
  "project_id": "PUBLIC-EXAMPLE-PROJECT",
  "revision_type": "metadata_only",
  "latest_revision": {"path": ".../latest-source.json", "version": "v0.7", "sha256": "..."},
  "assets": [
    {"asset_id": "HND-...", "asset_type": "HND", "source_version": "v0.7", "path": ".../handoff.json",
     "sha256": "...", "allowed_fields": ["tags", "keywords"], "expected_status": "candidate"}
  ],
  "terminology": {
    "skill_library": {"path": ".../terminology-governance-library.json", "sha256": "..."},
    "vault_library": {"path": ".../术语治理库/terminology-governance-library.json", "sha256": "..."},
    "maintenance_log": {"path": ".../terminology-maintenance-log.json", "sha256": "..."}
  },
  "requested_changes": {"tags_add": [], "tags_deprecate": [], "keywords_add": []}
}
```

规则：

- `latest_revision` 必须由上游明确指定版本、路径和 SHA-256；缺失或哈希不符即停止，不回退到旧目录或按文件名猜测。
- `assets` 只列本批要修订的机器源。`allowed_fields` 仅能包含 `tags`、`keywords`、`business`、`aliases`；科学正文、稳定 ID、来源、状态、证据等级和批准字段不属于元数据修订范围。
- 规范词新增、批准、退役、合并和拒绝必须追加到 `terminology-maintenance-log.json`，每条记录有唯一 `change_id`、词条状态、范围、理由和用户批准信息。日志只追加，不改写历史记录。
- Skill 词库 JSON、Vault 词库 JSON 和维护日志都必须逐文件核对 SHA-256；两份词库不一致时停止。
- `revise_metadata_batch.py` 只生成预检/预览，不写源资产。用户批准后，按新版本重新生成受影响 HND/知识卡，再走原有发布闸口。
