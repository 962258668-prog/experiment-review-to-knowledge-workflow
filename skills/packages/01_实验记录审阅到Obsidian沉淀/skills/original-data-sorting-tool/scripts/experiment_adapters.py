#!/usr/bin/env python3
"""Rule-driven experiment registry and reviewed-layout manifest compiler."""

from __future__ import annotations

import hashlib
import itertools
import json
import math
import re
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from common_experiment_pipeline import canonicalize_sort_rows
from process_calibration_qc import TencentXlsxReader, col_index


CELL_RE = re.compile(r"([A-Z]+)(\d+)$")


@dataclass(frozen=True)
class AdapterSpec:
    adapter_id: str
    raw_sheet: str
    sort_sheet: str
    import_sheet: str
    family: str
    calculation_mode: str
    rule_ids: tuple[str, ...]


ADAPTERS = [
    AdapterSpec("reference-interval", "参考区间", "参考区间排序", "参考区间导入表", "simple_sample_table", "x_to_y", ("3.1",)),
    AdapterSpec("curve-expiry", "校准曲线效期", "校准曲线效期排序", "校准曲线效期导入表", "multi_day_batch_matrix", "x_to_y", ("3.10",)),
    AdapterSpec("reportable-range", "可报告区间", "可报告区间排序", "可报告区间导入表", "dilution_series", "x_to_y", ("3.2",)),
    AdapterSpec("linearity", "线性区间", "线性区间排序", "线性区间导入表", "dilution_series", "x_to_y", ("3.2-extension",)),
    AdapterSpec("high-dose-hook", "高剂量", "高剂量钩状效应排序", "高剂量钩状效应导入表", "high_dose_rlu", "emission_passthrough", ("4-emission-passthrough",)),
    AdapterSpec("analytical-specificity", "分析特异性", "分析特异性排序", "分析特异性导入表", "interference_matrix", "x_to_y", ("3.6",)),
    AdapterSpec("quantitation-limit", "定量限", "定量限排序", "定量限导入表", "repeat_measurement_matrix", "x_to_y", ("3.5",)),
    AdapterSpec("detection-limit", "检出限", "检出限排序", "检出限导入表", "repeat_measurement_matrix", "x_to_y", ("3.5",)),
    AdapterSpec("blank-limit", "空白限", "空白限排序", "空白限导入表", "repeat_measurement_matrix", "x_to_y", ("3.5",)),
    AdapterSpec("trueness", "正确度", "正确度排序", "正确度导入表", "reference_material_matrix", "x_to_y", ("3.7",)),
    AdapterSpec("precision", "精密度", "精密度排序", "精密度导入表", "multi_day_batch_matrix", "x_to_y", ("3.4",)),
    AdapterSpec("calibrator-stability", "校准品", "校准品序号排序", "校准品导入表", "calibration_qc_composite", "x_to_y", ("3.11",)),
    AdapterSpec("qc-stability", "质控品", "质控品序号排序", "质控品导入表", "calibration_qc_composite", "x_to_y", ("3.11",)),
    AdapterSpec("anticoagulant", "抗凝剂", "抗凝剂排序", "抗凝剂导入表", "paired_sample_table", "x_to_y", ("3.8",)),
    AdapterSpec("applicable-sample", "适用样本类型", "适用样本类型排序", "适用样本类型导入表", "paired_sample_table", "x_to_y", ("3.9",)),
    AdapterSpec("sample-stability", "样本稳定性", "样本稳定性排序", "样本稳定性导入表", "stability_timepoint_matrix", "x_to_y", ("3.3",)),
]


def normalized_number(value: Any) -> str | None:
    if value is None or value == "" or isinstance(value, (datetime, bool)):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return format(number, ".12g")


def coordinate_parts(coordinate: str) -> tuple[int, int]:
    match = CELL_RE.fullmatch(coordinate)
    if not match:
        raise ValueError(f"无效单元格坐标：{coordinate}")
    return int(match.group(2)), col_index(match.group(1))


def coordinate_value(rows: dict[int, dict[str, Any]], coordinate: str) -> Any:
    match = CELL_RE.fullmatch(coordinate)
    if not match:
        raise ValueError(f"无效单元格坐标：{coordinate}")
    return rows.get(int(match.group(2)), {}).get(match.group(1), "")


def layout_signature(rows: dict[int, dict[str, Any]]) -> str:
    pattern = []
    for row_number, row in sorted(rows.items()):
        for column, value in sorted(row.items(), key=lambda item: col_index(item[0])):
            if value == "":
                continue
            kind = "n" if normalized_number(value) is not None else "s"
            pattern.append(f"{column}{row_number}:{kind}")
    return hashlib.sha256("\n".join(pattern).encode("utf-8")).hexdigest()


def _expected_coordinate(index: int, fixed: dict[int, str]) -> tuple[float, float]:
    before = max((item for item in fixed if item < index), default=None)
    after = min((item for item in fixed if item > index), default=None)
    if before is not None and after is not None:
        left = coordinate_parts(fixed[before])
        right = coordinate_parts(fixed[after])
        ratio = (index - before) / (after - before)
        return (
            left[0] + (right[0] - left[0]) * ratio,
            left[1] + (right[1] - left[1]) * ratio,
        )
    anchor = before if before is not None else after
    if anchor is None:
        return 1.0, 1.0
    row, column = coordinate_parts(fixed[anchor])
    return float(row), float(column)


def _assign_duplicate_group(
    indices: list[int], candidates: list[str], fixed: dict[int, str]
) -> dict[int, str]:
    if len(candidates) < len(indices):
        raise ValueError(f"候选源单元格不足：目标 {len(indices)}，候选 {len(candidates)}")
    expected = {index: _expected_coordinate(index, fixed) for index in indices}

    def cost(index: int, coordinate: str) -> float:
        row, column = coordinate_parts(coordinate)
        expected_row, expected_column = expected[index]
        return abs(row - expected_row) * 10 + abs(column - expected_column)

    if len(candidates) <= 8:
        best: tuple[float, tuple[str, ...]] | None = None
        for permutation in itertools.permutations(candidates, len(indices)):
            total = sum(cost(index, coordinate) for index, coordinate in zip(indices, permutation))
            if best is None or total < best[0]:
                best = total, permutation
        assert best is not None
        return dict(zip(indices, best[1]))
    remaining = set(candidates)
    assigned = {}
    for index in indices:
        coordinate = min(remaining, key=lambda item: cost(index, item))
        assigned[index] = coordinate
        remaining.remove(coordinate)
    return assigned


def compile_record_mapping(
    raw_rows: dict[int, dict[str, Any]], records: list[dict[str, Any]], value_key: str
) -> tuple[list[dict[str, Any]], int]:
    candidates: dict[str, list[str]] = defaultdict(list)
    for row_number, row in raw_rows.items():
        for column, value in row.items():
            normalized = normalized_number(value)
            if normalized is not None:
                candidates[normalized].append(f"{column}{row_number}")
    occurrences: dict[str, list[int]] = defaultdict(list)
    for index, record in enumerate(records):
        normalized = normalized_number(record.get(value_key))
        if normalized is None:
            raise ValueError(
                f"{record.get('source_sheet')}#{record.get('source_row')} 缺少可映射数值"
            )
        occurrences[normalized].append(index)
    fixed: dict[int, str] = {}
    duplicate_groups = []
    for value, indices in occurrences.items():
        available = candidates.get(value, [])
        if len(available) < len(indices):
            raise ValueError(f"原始页缺少数值 {value}：需要 {len(indices)}，找到 {len(available)}")
        if len(indices) == 1 and len(available) == 1:
            fixed[indices[0]] = available[0]
        else:
            duplicate_groups.append((indices, available))
    ambiguity_count = sum(len(indices) for indices, _ in duplicate_groups)
    for indices, available in sorted(duplicate_groups, key=lambda item: item[0][0]):
        fixed.update(_assign_duplicate_group(indices, available, fixed))
    mapping = []
    for index, record in enumerate(records):
        coordinate = fixed[index]
        source_value = coordinate_value(raw_rows, coordinate)
        if normalized_number(source_value) != normalized_number(record.get(value_key)):
            raise ValueError(f"布局编译内部错误：{coordinate} 与目标行 {record['source_row']} 不一致")
        mapping.append({
            "target_row": record["source_row"],
            "source_cell": coordinate,
        })
    return mapping, ambiguity_count


def validate_rule_contract(spec: AdapterSpec, records: list[dict[str, Any]]) -> dict[str, Any]:
    errors = []
    warnings = []
    if not records:
        errors.append("没有标准检测记录")
    for record in records:
        for key in ("serial", "number", "batch_label", "project", "sample_id", "reagent_lot", "application_time", "completion_time", "calibration_time"):
            if record.get(key) in (None, ""):
                errors.append(f"目标行 {record.get('source_row')} 缺少 {key}")
        if spec.calculation_mode == "x_to_y" and normalized_number(record.get("result")) is None:
            errors.append(f"目标行 {record.get('source_row')} 缺少回算 X")
        if spec.calculation_mode == "emission_passthrough":
            if record.get("result") not in (None, ""):
                errors.append(f"目标行 {record.get('source_row')} 的结果列应为空")
            if normalized_number(record.get("emission")) is None:
                errors.append(f"目标行 {record.get('source_row')} 缺少原始 RLU")
    if spec.adapter_id == "reference-interval":
        serials = [int(record["serial"]) for record in records]
        if serials != list(range(1, len(records) + 1)):
            errors.append("参考区间建立/验证序号未连续")
        serum = [record for record in records if record.get("context") == "参考区间验证-血清"]
        plasma = [record for record in records if record.get("context") == "参考区间验证-血浆"]
        if serum and plasma:
            if int(plasma[0]["number"]) != int(serum[-1]["number"]) + 1:
                errors.append("参考区间验证血清/血浆编号未顺延")
    if spec.family == "paired_sample_table":
        serials = [int(record["serial"]) for record in records]
        if serials != list(range(1, len(records) + 1)):
            errors.append("配对样本表序号不连续")
    if spec.adapter_id == "anticoagulant":
        qc_seen = False
        sample_seen = False
        grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for record in records:
            context = str(record.get("context", "")).strip()
            is_qc = bool(record.get("is_qc")) or "质控" in context
            if is_qc:
                qc_seen = True
                if sample_seen:
                    errors.append("抗凝剂质控记录未置于样本记录之前")
            else:
                sample_seen = True
                grouped[context].append(record)
        for context, members in grouped.items():
            numbers = [int(record["number"]) for record in members]
            if numbers != list(range(1, len(members) + 1)):
                errors.append(f"抗凝剂样本类型 {context} 编号未从 1 连续展开")
        if not qc_seen:
            warnings.append("抗凝剂源表未识别到质控记录；正式生成前需确认是否确实无质控")
    if spec.adapter_id in {"reportable-range", "linearity"}:
        for _, members in itertools.groupby(records, key=lambda item: item["batch_label"]):
            batch = list(members)
            if batch and int(batch[0]["number"]) != 1:
                errors.append(f"{batch[0]['batch_label']} 编号未从 1 开始")
    if spec.family in {"repeat_measurement_matrix", "calibration_qc_composite"}:
        grouped: dict[tuple[str, str, str], set[str]] = defaultdict(set)
        for record in records:
            grouped[(str(record["batch_label"]), str(record["context"]), str(record["sample_id"]))].add(str(record["number"]))
        conflicts = [key for key, values in grouped.items() if len(values) > 1]
        if conflicts:
            errors.append(f"重复测定未共享编号：{conflicts[:5]}")
    if spec.adapter_id == "sample-stability":
        warnings.append("样本稳定性按时间点重新编号；同一时间点内如有重复测定才共享编号")
    return {
        "status": "blocked" if errors else "passed",
        "rule_ids": list(spec.rule_ids),
        "record_count": len(records),
        "errors": errors[:50],
        "warnings": warnings,
    }


def compile_manifest(
    raw: TencentXlsxReader,
    reviewed: TencentXlsxReader,
    raw_path: Path | None = None,
    reviewed_path: Path | None = None,
) -> dict[str, Any]:
    adapters = []
    for spec in ADAPTERS:
        if spec.raw_sheet not in raw.sheets:
            raise ValueError(f"处理前文件缺少原始页：{spec.raw_sheet}")
        if spec.sort_sheet not in reviewed.sheets or spec.import_sheet not in reviewed.sheets:
            raise ValueError(f"审核模板缺少输出页：{spec.sort_sheet}/{spec.import_sheet}")
        _, records, _ = canonicalize_sort_rows(reviewed, spec.sort_sheet)
        value_key = "emission" if spec.calculation_mode == "emission_passthrough" else "result"
        mapping, ambiguity_count = compile_record_mapping(raw.rows(spec.raw_sheet), records, value_key)
        rule_validation = validate_rule_contract(spec, records)
        if rule_validation["status"] != "passed":
            raise ValueError(f"{spec.sort_sheet} 规则验证失败：{rule_validation['errors']}")
        adapters.append({
            **asdict(spec),
            "rule_ids": list(spec.rule_ids),
            "source_layout_signature": layout_signature(raw.rows(spec.raw_sheet)),
            "record_count": len(records),
            "ambiguous_value_rows_resolved": ambiguity_count,
            "mapping": mapping,
            "rule_validation": rule_validation,
        })
    return {
        "schema_version": 1,
        "policy": "rules-drive-behavior-reviewed-pair-validates-layout",
        "raw": str(raw_path) if raw_path else "",
        "reviewed_template": str(reviewed_path) if reviewed_path else "",
        "adapter_count": len(adapters),
        "total_records": sum(item["record_count"] for item in adapters),
        "adapters": adapters,
    }


def load_manifest(path: Path) -> dict[str, Any]:
    manifest = json.loads(path.read_text(encoding="utf-8"))
    if manifest.get("schema_version") != 1:
        raise ValueError(f"不支持的适配器布局清单版本：{manifest.get('schema_version')}")
    return manifest
