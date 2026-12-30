#!/usr/bin/env python3
"""Render one structured review source into synchronized JSON and Markdown."""
from __future__ import annotations

import argparse, json, re
from pathlib import Path

STATUS_LABELS = {"draft": "分析草稿（draft）", "review_draft": "审阅草案（review draft）",
                 "candidate": "候选，尚未确认（candidate）", "published": "已确认发布（published）"}

TYPE_LABELS = {
    "RAW": "原始实验记录", "HND": "实验交付包", "OBS": "现象卡",
    "ISS": "开放问题卡", "FND": "证据结论卡", "RULE": "经验规则卡",
    "REF": "外部知识卡", "DEC": "决策记录", "ACT": "决策后实验行动",
    "RM": "阶段路线图", "STG": "阶段汇报", "CHG": "变更记录",
    "JR": "联合审阅",
}

FIELD_LABELS = {
    "plan": "实验者原计划（plan）",
    "source_id": "来源编号（source_id）", "file_id": "文件编号（file_id）",
    "url": "来源链接（url）", "tencent_doc_url": "腾讯文档链接（tencent_doc_url）",
    "location": "来源定位（location）", "sheet_id": "工作表编号（sheet_id）",
    "sheet_name": "工作表名称（sheet_name）", "range": "读取范围（range）",
    "evidence_level": "证据等级（evidence_level）", "claim": "主张（claim）",
    "result": "结果（result）", "conclusion": "结论（conclusion）",
    "limitation": "限制（limitation）", "status": "状态（status）",
    "relation_type": "关系类型（relation_type）", "relation_label": "关系说明（relation_label）",
    "internal_link": "项目内链接", "title": "标题（title）", "summary": "摘要（summary）",
    "task_mode": "任务模式（task_mode）", "source": "来源类型（source）",
    "source_url": "来源链接（source_url）", "candidate_file_id": "候选文件编号（candidate_file_id）",
    "document_type": "文档类型（document_type）", "non_empty_cells": "非空单元格数（non_empty_cells）",
    "formula_cells": "公式单元格数（formula_cells）", "content_sha256": "内容哈希（content_sha256）",
    "cache": "缓存（cache）", "cache_status": "缓存状态（cache_status）",
    "read_status": "读取状态（read_status）", "images_skipped": "跳过图片（images_skipped）",
    "last_modify_time": "在线修改时间（last_modify_time）",
    "last_modify_time_local": "本地修改时间（last_modify_time_local）",
    "online_checked_at": "在线核对时间（online_checked_at）", "date_cell": "日期单元格（date_cell）",
    "date_raw_excel_serial": "原始 Excel 日期序列（date_raw_excel_serial）",
    "identity_metadata_processing": "身份与元数据处理（identity_metadata_processing）",
    "identity_card_registry": "身份卡注册表（identity_card_registry）",
    "machine_source": "机器版身份卡（machine_source）",
    "human_review_copy": "人工审阅版身份卡（human_review_copy）",
    "validation": "校验结果（validation）", "handling": "处理方式（handling）",
    "snapshot_rule": "快照规则（snapshot_rule）", "sources": "来源条目（sources）",
    "purpose": "实验目的（purpose）", "principle": "实验原理（principle）",
    "platform": "平台（platform）", "sampling": "采样方式（sampling）",
    "groups": "实验分组（groups）", "design_limitations": "设计限制（design_limitations）",
    "location": "来源定位（location）", "observation": "观察（observation）",
    "interpretation": "解释（interpretation）", "item": "计算项目（item）",
    "formula": "计算公式（formula）", "result": "计算结果（result）",
    "check": "复核说明（check）", "level": "结论层级（level）",
    "claim": "主张（claim）", "boundary": "结论边界（boundary）",
    "severity": "严重程度（severity）", "issue": "问题（issue）",
    "suggestion": "建议（suggestion）", "priority": "优先级（priority）",
    "design": "实验设计（design）", "criterion": "判定标准（criterion）",
    "evidence_type": "证据类型（evidence_type）", "supports": "支持判断（supports）",
}

LINK_META_KEYS = {
    "link_target", "wikilink_target", "display_type", "type_prefix",
    "display_type_label", "type_label", "display_summary",
}
READABLE_LINK_RE = re.compile(
    r"^(RAW|HND|OBS|ISS|FND|RULE|REF|DEC|ACT|RM|STG|CHG|JR)｜([^：\r\n]+)：(.+)$"
)


def load(path: Path):
    if path.suffix.lower() == ".json":
        return json.loads(path.read_text(encoding="utf-8"))
    try:
        import yaml
    except ImportError as exc:
        raise SystemExit("YAML 输入需要 Python PyYAML；也可改用 JSON") from exc
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _plain(value):
    """把机器对象转换成可读文本，正文不暴露 JSON 代码块。"""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "是" if value else "否"
    if isinstance(value, (str, int, float)):
        return str(value)
    if isinstance(value, list):
        return "；".join(_plain(item) for item in value)
    if isinstance(value, dict):
        link = readable_wikilink(value)
        parts = [link] if link else []
        parts.extend(
            f"{field_label(str(key))}：{_plain(item)}"
            for key, item in value.items()
            if key not in LINK_META_KEYS and item not in (None, "", [], {})
        )
        return "；".join(parts)
    return str(value)


def field_label(key: str) -> str:
    return FIELD_LABELS.get(key, f"字段（{key}）")


def readable_wikilink(value):
    if not isinstance(value, dict):
        return ""
    target = str(value.get("link_target") or value.get("wikilink_target") or "").strip()
    if not target:
        return ""
    type_code = str(value.get("display_type") or value.get("type_prefix") or "").strip().upper()
    type_label = str(value.get("display_type_label") or value.get("type_label") or TYPE_LABELS.get(type_code, "")).strip()
    summary = str(value.get("display_summary") or value.get("title") or value.get("summary") or "").strip()
    if type_code not in TYPE_LABELS or type_label != TYPE_LABELS[type_code] or not summary:
        raise ValueError(f"项目内链接缺少规范展示字段: {value}")
    if "\n" in target or "|" in target or "]]" in target or "\n" in summary:
        raise ValueError(f"项目内链接包含非法换行或分隔符: {value}")
    return f"[[{target}|{type_code}｜{type_label}：{summary}]]"


def _table(rows):
    if not rows:
        return ""
    display_rows = []
    for original in rows:
        row = dict(original)
        link = readable_wikilink(row)
        for key in LINK_META_KEYS:
            row.pop(key, None)
        if link:
            row["internal_link"] = link
        display_rows.append(row)
    keys = []
    for row in display_rows:
        for key in row:
            if key not in keys:
                keys.append(key)
    if not keys:
        return ""
    out = ["| " + " | ".join(field_label(str(key)) for key in keys) + " |", "| " + " | ".join(["---"] * len(keys)) + " |"]
    for row in display_rows:
        out.append("| " + " | ".join(_plain(row.get(k, "")).replace("|", "\\|").replace("\n", "<br>") for k in keys) + " |")
    return "\n".join(out)


def business_table(value):
    if not isinstance(value, dict):
        return ""
    labels = {
        "business_unit": "事业部（business_unit）", "project_group": "项目群（project_group）",
        "product_line": "产品线（product_line）", "business_objective": "业务目标（business_objective）",
        "evidence_use": "证据用途（evidence_use）", "decision_impact": "决策影响（decision_impact）",
        "impact_scope": "影响范围（impact_scope）", "reuse_scope": "复用范围（reuse_scope）",
        "stakeholders": "关联角色（stakeholders）", "transfer_status": "转化状态（transfer_status）"
    }
    rows = []
    for key, item in value.items():
        rows.append({"字段": labels.get(key, key), "内容": _plain(item)})
    return _table(rows)


def identity_table(value):
    if not isinstance(value, dict):
        return ""
    labels = {
        "identity_card_id": "身份卡编号（identity_card_id）",
        "identity_card_version": "身份卡版本（identity_card_version）",
        "identity_card_status": "身份卡状态（identity_card_status）",
        "department_path": "部门路径（department_path）",
        "team": "团队（team）", "platform": "平台（platform）",
        "subproject": "子项目（subproject）", "owner": "负责人（owner）",
        "approved_by": "批准人（approved_by）",
    }
    rows = []
    for key, item in value.items():
        rows.append({"字段": labels.get(key, key), "内容": _plain(item)})
    return _table(rows)


def render_value(value):
    if value in (None, "", [], {}):
        return ""
    if isinstance(value, dict):
        # 常见的对象数组（来源、证据、计算、下一步）使用表格，其他对象使用条目。
        lines = []
        for key, item in value.items():
            label = field_label(str(key))
            if isinstance(item, list) and item and all(isinstance(x, dict) for x in item):
                lines.append(f"### {label}")
                lines.append(_table(item))
            elif isinstance(item, list):
                lines.append(f"- **{label}**：")
                lines.extend(f"  - {_plain(x)}" for x in item)
            elif isinstance(item, dict):
                lines.append(f"- **{label}**：")
                lines.extend(f"  - {field_label(str(k))}：{_plain(v)}" for k, v in item.items())
            else:
                lines.append(f"- **{label}**：{_plain(item)}")
        return "\n".join(lines)
    if isinstance(value, list):
        if all(isinstance(x, dict) for x in value):
            return _table(value)
        return "\n".join(f"- {_plain(x)}" for x in value)
    return _plain(value)


def section(title, value):
    body = render_value(value)
    return f"## {title}\n\n{body}\n" if body else ""


def safe_filename_component(value: str) -> str:
    value = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", value.strip())
    value = re.sub(r"\s+", "_", value)
    value = re.sub(r"_+", "_", value).strip(" ._")
    if not value:
        raise SystemExit("title 无法生成有效的中文实验名称文件名")
    return value[:100].rstrip(" ._")


def validate_readable_wikilinks(markdown: str) -> None:
    for match in re.finditer(r"\[\[([^\]]+)\]\]", markdown):
        # Markdown tables escape the alias separator as ``\|``.  Validate the
        # logical Wikilink rather than treating that escape as part of target.
        inner = match.group(1).replace(r"\|", "|")
        if "|" not in inner:
            raise SystemExit(f"Markdown 正文存在裸 Wikilink: [[{inner}]]")
        target, alias = inner.split("|", 1)
        alias_match = READABLE_LINK_RE.fullmatch(alias.strip())
        if (
            not target.strip() or not alias_match
            or alias_match.group(2) != TYPE_LABELS[alias_match.group(1)]
            or not alias_match.group(3).strip()
        ):
            raise SystemExit(f"Markdown 正文 Wikilink 不符合人机双层格式: [[{inner}]]")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("source", type=Path)
    ap.add_argument("output_dir", type=Path)
    ap.add_argument("--status", choices=sorted(STATUS_LABELS), default=None,
                    help="显式覆盖输出状态；不提供时沿用结构化源状态")
    ap.add_argument("--approved-by", default=None)
    ap.add_argument("--approval-scope", default=None)
    args = ap.parse_args()
    data = load(args.source)
    required = ["package_id", "title", "project_id", "status", "source_refs", "conclusions", "tags", "keywords"]
    missing = [x for x in required if x not in data]
    if missing: raise SystemExit("缺少必填字段: " + ", ".join(missing))
    for key in ("tags", "keywords"):
        values = data[key]
        if not isinstance(values, list) or not values or any(not isinstance(v, str) or not v.strip() for v in values):
            raise SystemExit(f"{key} 必须是非空字符串数组")
        normalized = [v.strip() for v in values]
        if len(normalized) != len(set(normalized)):
            raise SystemExit(f"{key} 不得包含重复值")
    aggregate = "experiment_date_start" in data or "experiment_date_end" in data
    if aggregate:
        for key in ("experiment_date_start", "experiment_date_end"):
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(data.get(key, ""))):
                raise SystemExit(f"{key} 必须为 YYYY-MM-DD")
        date_prefix = f"{data['experiment_date_start']}至{data['experiment_date_end']}"
        display_date = date_prefix
    else:
        if "experiment_date" not in data: raise SystemExit("缺少必填字段: experiment_date")
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(data["experiment_date"])):
            raise SystemExit("experiment_date 必须为 YYYY-MM-DD")
        date_prefix = str(data["experiment_date"]); display_date = date_prefix
    data = dict(data)
    if "review_version" in data:
        if not isinstance(data["review_version"], str) or not data["review_version"].strip():
            raise SystemExit('review_version 必须是非空文本，请从原版本核实并加引号')
    if args.status:
        if args.status == "published" and (not args.approved_by or not args.approval_scope):
            raise SystemExit("生成 published 版本必须显式提供 --approved-by 和 --approval-scope")
        data["status"] = args.status
    if data["status"] not in STATUS_LABELS: raise SystemExit("不支持的 status: " + str(data["status"]))
    if data["status"] == "published":
        data["approved_by"] = args.approved_by or data.get("approved_by")
        data["approval_scope"] = args.approval_scope or data.get("approval_scope")
        if not data["approved_by"] or not data["approval_scope"]:
            raise SystemExit("published 版本必须有 approved_by 和 approval_scope；请显式提供批准信息")
        data.setdefault("published_by", data["approved_by"])
    data["status_label"] = STATUS_LABELS[data["status"]]
    args.output_dir.mkdir(parents=True, exist_ok=True)
    title = str(data["title"]).strip()
    if not title or not re.search(r"[\u3400-\u9fff]", title):
        raise SystemExit("title 必须是非空中文实验名称")
    title_slug = safe_filename_component(title)
    base = f"{date_prefix}_HND_{title_slug}__{data['package_id']}"
    for suffix in (".json", ".md"):
        target = args.output_dir / f"{base}{suffix}"
        if target.exists():
            raise SystemExit(f"输出文件已存在，拒绝覆盖：{target}；请使用新版本或新目录")
    legacy_base = f"{date_prefix}_{data['package_id']}"
    existing_aliases = data.get("aliases") or []
    if isinstance(existing_aliases, str):
        existing_aliases = [existing_aliases]
    if not isinstance(existing_aliases, list):
        raise SystemExit("aliases 必须是字符串数组")
    aliases = list(dict.fromkeys([data["package_id"], legacy_base] + [str(item) for item in existing_aliases]))
    data["aliases"] = aliases
    fm = ["---", "type: handoff", f"package_id: {data['package_id']}",
          "title: " + json.dumps(title, ensure_ascii=False),
          "aliases: " + json.dumps(aliases, ensure_ascii=False), f"status: {data['status']}",
          f"status_label: {data['status_label']}", f"project_id: {data['project_id']}",
          "tags: " + json.dumps(data["tags"], ensure_ascii=False),
          "keywords: " + json.dumps(data["keywords"], ensure_ascii=False)]
    if data.get("identity"):
        fm.append("identity: " + json.dumps(data["identity"], ensure_ascii=False))
    for key in ("experiment_date", "experiment_date_start", "experiment_date_end", "review_version", "approved_by", "approved_at", "approval_scope"):
        if data.get(key) not in (None, ""):
            value = json.dumps(data[key], ensure_ascii=False) if key == "review_version" else data[key]
            fm.append(f"{key}: {value}")
    fm.extend(["---", ""])
    md = fm + [f"# HND｜实验交付包：{title}", "", f"- 包编号：`{data['package_id']}`",
          f"- 实验日期：`{display_date}`", f"- 状态：{data['status_label']}", ""]
    labels = [("审阅范围", "review_scope"), ("实验目的与设计", "design"), ("实验原理与文献", "literature_evidence"),
              ("实验结果", "evidence_items"), ("关键计算", "calculations"), ("分层结论", "conclusions"),
              ("开放风险", "open_risks"), ("实验者原计划（未执行状态以来源为准）", "experimenter_plans"), ("审阅建议" if data.get("experimenter_plans") else "下一步实验", "next_experiments"), ("来源", "source_refs"),
              ("用户事实校正", "user_fact_corrections"), ("关联资产", "display_relations")]
    for title, key in labels: md.append(section(title, data.get(key)))
    if data.get("identity"):
        md.extend(["## 身份与元数据处理", "", identity_table(data["identity"]), ""])
        if data.get("identity_metadata_processing"):
            md.extend(["- **身份卡与元数据处理说明（identity_metadata_processing）**：" + _plain(data["identity_metadata_processing"]), ""])
    if data.get("business"):
        md.extend(["## 组织与业务元数据", "", business_table(data["business"]), ""])
    markdown = "\n".join(md)
    if "```json" in markdown or re.search(r"```\s*\n\s*[\[{]", markdown):
        raise SystemExit("Markdown 正文禁止包含 JSON 代码块")
    validate_readable_wikilinks(markdown)
    (args.output_dir / f"{base}.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    (args.output_dir / f"{base}.md").write_text(markdown, encoding="utf-8")
    print(json.dumps({"json": str(args.output_dir / f"{base}.json"), "markdown": str(args.output_dir / f"{base}.md")}, ensure_ascii=False))


if __name__ == "__main__": raise SystemExit(main())
