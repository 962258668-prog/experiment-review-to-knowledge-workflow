#!/usr/bin/env python3
"""Shared mapping, curve-selection, ELISA recalculation, and audit primitives."""

from __future__ import annotations

import hashlib
import json
import re
from collections import defaultdict
from datetime import datetime, time, timedelta
from pathlib import Path
from typing import Any, Iterable

from process_calibration_qc import (
    EXPECTED_SHA256,
    TencentXlsxReader,
    excel_datetime,
    find_header,
    run_elisa_groups,
    sha256,
)


IMPORT_FIELDS = [
    "序号", "编号", "项目名称", "结果", "单位", "发光值", "试剂批号",
    "校准品批号", "申请时间", "完成时间", "校准时间",
]

FIELD_TO_KEY = {
    "序号": "serial",
    "编号": "number",
    "批次": "batch_label",
    "项目名称": "project",
    "样品编号": "sample_id",
    "结果": "result",
    "单位": "unit",
    "发光值": "emission",
    "试剂批号": "reagent_lot",
    "校准品批号": "calibrator_lot",
    "质控品批号": "calibrator_lot",
    "申请时间": "application_time",
    "完成时间": "completion_time",
    "校准时间": "calibration_time",
    "X值": "aux_x",
    "Y值": "aux_y",
}

TIME_FIELDS = {"申请时间", "完成时间", "校准时间"}
ERROR_VALUES = ("#REF!", "#DIV/0!", "#VALUE!", "#N/A", "#NAME?", "#NUM!", "#NULL!")
CALCULATION_MODES = {"x_to_y", "emission_passthrough"}
INSTRUMENT_RESULT_INTERVAL_SECONDS = {
    "i2910": 18,
    "shine i2910": 18,
    "i1910": 30,
    "shine i1910": 30,
}

CHINESE_DIGITS = {
    "零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4,
    "五": 5, "六": 6, "七": 7, "八": 8, "九": 9,
}


def _stable_seconds(seed: str, namespace: str, minimum: int, maximum: int) -> int:
    """Return a reproducible pseudo-random integer in an inclusive range."""
    if minimum > maximum:
        raise ValueError(f"随机范围无效：{minimum}>{maximum}")
    digest = hashlib.sha256(f"{seed}|{namespace}".encode("utf-8")).digest()
    return minimum + int.from_bytes(digest[:8], "big") % (maximum - minimum + 1)


def result_interval_seconds(instrument_model: str) -> int:
    normalized = re.sub(r"\s+", " ", str(instrument_model or "").strip().lower())
    for label, seconds in INSTRUMENT_RESULT_INTERVAL_SECONDS.items():
        if label in normalized or normalized in label:
            return seconds
    raise ValueError(f"无法识别仪器检测节拍：{instrument_model!r}；支持 i2910=18秒、i1910=30秒")


def is_uniformity_record(record: dict[str, Any]) -> bool:
    if record.get("uniformity_mode") or record.get("numbering_mode") == "per_test":
        return True
    searchable = "|".join(
        str(record.get(key, ""))
        for key in ("experiment_type", "context_name", "context", "section_id", "source_sheet")
    )
    return "均匀性" in searchable


def physical_sample_key(record: dict[str, Any], row_index: int = 0) -> str:
    """Identify one physical sample; uniformity tests are deliberately unique."""
    explicit = str(record.get("physical_sample_key", "")).strip()
    if explicit:
        return explicit
    common = [
        record.get("event_id") or record.get("event_key") or "",
        normalize_batch_identity(record.get("batch_label") or record.get("batch") or ""),
        record.get("context") or record.get("timepoint") or "",
        normalize_sample_identity(record.get("sample_id") or record.get("sample") or ""),
    ]
    base = "|".join(str(value).strip() for value in common)
    if is_uniformity_record(record):
        unique = (
            record.get("source_cell") or record.get("source_row")
            or record.get("repeat_index") or row_index
        )
        return f"{base}|uniformity-test:{unique}"
    return base


def _chinese_integer(value: str) -> int | None:
    if not value:
        return None
    if value.isdigit():
        return int(value)
    if value == "十":
        return 10
    if "十" in value:
        left, right = value.split("十", 1)
        tens = CHINESE_DIGITS.get(left, 1) if left else 1
        ones = CHINESE_DIGITS.get(right, 0) if right else 0
        return tens * 10 + ones
    if all(char in CHINESE_DIGITS for char in value):
        result = 0
        for char in value:
            result = result * 10 + CHINESE_DIGITS[char]
        return result
    return None


def normalize_batch_identity(value: Any) -> str:
    """Normalize equivalent labels such as 批次1 and 批次一 without changing display text."""
    normalized = re.sub(r"\s+", "", str(value or "")).replace("：", ":").lower()
    match = re.search(r"批次(?:第)?([0-9]+|[零〇一二两三四五六七八九十]+)", normalized)
    if match:
        number = _chinese_integer(match.group(1))
        if number is not None:
            return f"batch:{number}"
    return normalized


def normalize_sample_identity(value: Any) -> str:
    """Normalize display aliases while preserving the source label for output."""
    normalized = re.sub(r"\s+", "", str(value or "")).upper()
    return re.sub(r"^质控品(?=QC\d+$)", "", normalized)


def _natural_key(value: Any) -> tuple[Any, ...]:
    parts = re.split(r"(\d+)", re.sub(r"\s+", "", str(value or "")).lower())
    return tuple((0, int(part)) if part.isdigit() else (1, part) for part in parts)


def _record_date_key(record: dict[str, Any]) -> tuple[int, str]:
    value = (
        record.get("experiment_date") or record.get("detection_date")
        or record.get("event_date")
    )
    if isinstance(value, datetime):
        return 0, value.date().isoformat()
    if hasattr(value, "isoformat"):
        return 0, value.isoformat()
    raw = str(value or "").strip()
    if raw:
        return 0, raw[:10]
    return 1, ""


def _timepoint_key(value: Any, fallback: int) -> tuple[int, int, int]:
    normalized = re.sub(r"\s+", "", str(value or "")).lower()
    match = re.fullmatch(r"(\d+(?:\.\d+)?)h", normalized)
    if match:
        return 0, int(float(match.group(1)) * 1000), fallback
    match = re.fullmatch(r"(\d+)月", normalized)
    if match:
        return 1, int(match.group(1)), fallback
    match = re.fullmatch(r"冻融(?:前|0次)", normalized)
    if match:
        return 2, 0, fallback
    match = re.fullmatch(r"冻融(\d+)次", normalized)
    if match:
        return 2, int(match.group(1)), fallback
    return 3, fallback, fallback


def logical_sort_records(
    records: list[dict[str, Any]],
    *,
    inplace: bool = True,
) -> list[dict[str, Any]]:
    """Order records by date, block, batch, timepoint, sample type/sample, repeat.

    Explicit ``*_order`` fields win. Missing order fields use first appearance as
    a stable fallback, except recognized batch/timepoint/sample labels which use
    their natural numeric order. Display labels are never rewritten.
    """
    indexed = list(enumerate(records))

    def first_seen(values: Iterable[str]) -> dict[str, int]:
        return {value: index for index, value in enumerate(dict.fromkeys(values))}

    stages = first_seen(
        str(record.get("experiment_block") or record.get("stage")
            or record.get("section_id") or record.get("section") or "")
        for _, record in indexed
    )
    batches = first_seen(normalize_batch_identity(
        record.get("batch_identity") or record.get("batch_label") or record.get("batch")
    ) for _, record in indexed)
    timepoints = first_seen(
        str(record.get("timepoint") or record.get("context") or "")
        for _, record in indexed
    )
    sample_types = first_seen(
        str(record.get("sample_type") or "") for _, record in indexed
    )

    def explicit_or(value: Any, fallback: Any) -> tuple[int, Any]:
        if value is None or value == "":
            return 1, fallback
        try:
            return 0, float(value)
        except (TypeError, ValueError):
            return 0, str(value)

    def key(item: tuple[int, dict[str, Any]]) -> tuple[Any, ...]:
        source_index, record = item
        stage_label = str(record.get("experiment_block") or record.get("stage")
                          or record.get("section_id") or record.get("section") or "")
        batch_identity = normalize_batch_identity(
            record.get("batch_identity") or record.get("batch_label") or record.get("batch")
        )
        batch_match = re.fullmatch(r"batch:(\d+)", batch_identity)
        batch_fallback: Any = (
            (0, int(batch_match.group(1))) if batch_match
            else (1, batches[batch_identity])
        )
        point = str(record.get("timepoint") or record.get("context") or "")
        sample_type = str(record.get("sample_type") or "")
        sample = normalize_sample_identity(record.get("sample_id") or record.get("sample"))
        repeat = record.get("repeat_index")
        if repeat in (None, ""):
            repeat = record.get("test_order") or record.get("source_row") or source_index
        return (
            _record_date_key(record),
            explicit_or(record.get("stage_order"), stages[stage_label]),
            explicit_or(record.get("batch_order"), batch_fallback),
            explicit_or(record.get("timepoint_order"), _timepoint_key(point, timepoints[point])),
            explicit_or(record.get("sample_type_order"), sample_types[sample_type]),
            explicit_or(record.get("sample_order"), _natural_key(sample)),
            explicit_or(record.get("repeat_index"), repeat),
            source_index,
        )

    ordered = [record for _, record in sorted(indexed, key=key)]
    if inplace:
        records[:] = ordered
    return ordered


def assign_physical_sample_numbers(
    records: list[dict[str, Any]],
    reset_key: Any | None = None,
    start: int = 1,
) -> None:
    """Assign one number per physical sample, except per-test uniformity records."""
    counters: dict[str, int] = defaultdict(lambda: start - 1)
    assigned: dict[tuple[str, str], int] = {}
    for row_index, record in enumerate(records, 1):
        scope = str(reset_key(record) if callable(reset_key) else record.get(reset_key, "")) \
            if reset_key else "__all__"
        key = physical_sample_key(record, row_index)
        record["physical_sample_key"] = key
        lookup = (scope, key)
        if lookup not in assigned:
            counters[scope] += 1
            assigned[lookup] = counters[scope]
        record["number"] = assigned[lookup]


def mark_uniformity_records(
    records: list[dict[str, Any]],
    application_boundary_key: str | None = None,
) -> None:
    """Mark uniformity tests as independent samples and optional forced rounds."""
    previous = object()
    for index, record in enumerate(records, 1):
        record["uniformity_mode"] = True
        record["numbering_mode"] = "per_test"
        record["physical_sample_key"] = f"uniformity-test:{index}:{record.get('source_cell', '')}"
        if application_boundary_key:
            value = record.get(application_boundary_key)
            if index > 1 and value != previous:
                record["force_new_application_before"] = True
            previous = value


def apply_header_metadata(
    records: list[dict[str, Any]],
    metadata: dict[str, Any],
    source_cells: dict[str, str] | None = None,
) -> None:
    """Propagate once-entered header metadata without hiding conflicts."""
    allowed = {"project", "unit", "reagent_lot", "calibrator_lot"}
    unsupported = sorted(set(metadata) - allowed)
    if unsupported:
        raise ValueError(f"不支持的表头公共元数据字段：{unsupported}")
    for record in records:
        trace = record.setdefault("header_metadata_sources", {})
        for key, value in metadata.items():
            if is_blank(value):
                continue
            existing = record.get(key)
            if not is_blank(existing) and str(existing).strip() != str(value).strip():
                raise ValueError(
                    f"{record.get('source_sheet')}#{record.get('source_row')} 表头元数据冲突："
                    f"{key}={existing!r}/{value!r}"
                )
            record[key] = value
            if source_cells and source_cells.get(key):
                trace[key] = source_cells[key]


def _physical_blocks(records: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    blocks: list[list[dict[str, Any]]] = []
    for index, record in enumerate(records, 1):
        key = physical_sample_key(record, index)
        record["physical_sample_key"] = key
        if not blocks or blocks[-1][0]["physical_sample_key"] != key:
            blocks.append([record])
        else:
            blocks[-1].append(record)
    return blocks


def schedule_application_batches(
    records: list[dict[str, Any]],
    start: datetime,
    instrument_model: str = "i2910",
    capacity: int | None = None,
    within_round_offset_seconds: int = 10,
    new_round_gap_minutes: tuple[int, int] = (5, 10),
    first_result_delay_minutes: tuple[int, int] = (20, 23),
    random_seed: str = "",
    batch_id_prefix: str = "application",
) -> None:
    """Schedule records by physical-sample capacity and instrument cadence.

    A batch is a real application round. Within one batch, contiguous physical
    sample blocks with different repeat counts form application segments whose
    application time advances by 10 seconds. A new batch starts 5-10 minutes
    after the preceding batch's final completion time.
    """
    if not records:
        return
    cadence = result_interval_seconds(instrument_model)
    seed = random_seed or f"{start.isoformat()}|{instrument_model}|{len(records)}"
    blocks = _physical_blocks(records)
    normalized_model = str(instrument_model).lower()
    resolved_capacity = capacity
    if resolved_capacity is None:
        resolved_capacity = 60 if "i2910" in normalized_model else len(blocks)
    if resolved_capacity <= 0:
        raise ValueError("单轮申请容量必须大于 0")
    rounds: list[list[list[dict[str, Any]]]] = []
    current: list[list[dict[str, Any]]] = []
    current_keys: set[str] = set()
    for block in blocks:
        key = block[0]["physical_sample_key"]
        force = bool(block[0].get("force_new_application_before"))
        new_sample_count = 0 if key in current_keys else 1
        if current and (force or len(current_keys) + new_sample_count > resolved_capacity):
            rounds.append(current)
            current = []
            current_keys = set()
        current.append(block)
        current_keys.add(key)
    if current:
        rounds.append(current)

    # Instrument logs commonly provide minute precision. Generated application
    # times must retain a reproducible, non-zero seconds component.
    round_start = start.replace(
        second=_stable_seconds(seed, "first-application-second", 1, 59),
        microsecond=0,
    )
    detection_order = 0
    for round_index, round_blocks in enumerate(rounds, 1):
        physical_count = len({block[0]["physical_sample_key"] for block in round_blocks})
        if physical_count > resolved_capacity:
            raise ValueError(
                f"第 {round_index} 轮物理样本数 {physical_count} 超过容量 {resolved_capacity}"
            )
        segment_index = 1
        segment_time = round_start
        previous_test_count: int | None = None
        ordered_records: list[dict[str, Any]] = []
        round_numbers: dict[str, int] = {}
        for block in round_blocks:
            test_count = len(block)
            if previous_test_count is not None and test_count != previous_test_count:
                segment_index += 1
                segment_time += timedelta(seconds=within_round_offset_seconds)
            for record in block:
                detection_order += 1
                batch_id = f"{batch_id_prefix}-{round_index:03d}"
                sample_key = str(record["physical_sample_key"])
                if sample_key not in round_numbers:
                    round_numbers[sample_key] = len(round_numbers) + 1
                record["number"] = round_numbers[sample_key]
                record["numbering_scope"] = batch_id
                record["application_batch_id"] = batch_id
                record["application_segment_id"] = f"{batch_id}-segment-{segment_index:02d}"
                record["application_time"] = segment_time
                record["application_physical_sample_count"] = physical_count
                record["application_capacity"] = resolved_capacity
                record["result_interval_seconds"] = cadence
                record["schedule_random_seed"] = seed
                record["detection_order_in_schedule"] = detection_order
                ordered_records.append(record)
            previous_test_count = test_count
        delay_seconds = _stable_seconds(
            seed,
            f"first-result-delay:{round_index}",
            first_result_delay_minutes[0] * 60,
            first_result_delay_minutes[1] * 60,
        )
        completion_anchor = max(record["application_time"] for record in ordered_records)
        for result_index, record in enumerate(ordered_records):
            record["first_result_delay_seconds"] = delay_seconds
            record["completion_time"] = completion_anchor + timedelta(
                seconds=delay_seconds + result_index * cadence
            )
        if round_index < len(rounds):
            gap_seconds = _stable_seconds(
                seed,
                f"new-application-gap:{round_index + 1}",
                new_round_gap_minutes[0] * 60,
                new_round_gap_minutes[1] * 60,
            )
            for record in ordered_records:
                record["next_application_gap_seconds"] = gap_seconds
            round_start = ordered_records[-1]["completion_time"] + timedelta(seconds=gap_seconds)


def audit_application_schedule(
    records: list[dict[str, Any]], capacity: int | None = None
) -> dict[str, Any]:
    errors: list[str] = []
    batches: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        batches[str(record.get("application_batch_id", ""))].append(record)
    if "" in batches:
        errors.append("存在缺少 application_batch_id 的记录")
    ordered = [(key, value) for key, value in batches.items() if key]
    ordered.sort(key=lambda item: min(record["application_time"] for record in item[1]))
    previous_completion: datetime | None = None
    for batch_id, members in ordered:
        members = sorted(
            members, key=lambda record: int(record.get("detection_order_in_schedule") or 0)
        )
        resolved_capacity = capacity or int(members[0].get("application_capacity") or 0)
        physical_count = len({record.get("physical_sample_key") for record in members})
        if resolved_capacity and physical_count > resolved_capacity:
            errors.append(f"{batch_id} 物理样本数 {physical_count} 超过 {resolved_capacity}")
        expected_numbers: dict[str, int] = {}
        for record in members:
            sample_key = str(record.get("physical_sample_key", ""))
            if sample_key not in expected_numbers:
                expected_numbers[sample_key] = len(expected_numbers) + 1
            if record.get("number") != expected_numbers[sample_key]:
                errors.append(
                    f"{batch_id} 编号未按本轮物理样本从 1 连续生成："
                    f"{record.get('number')} != {expected_numbers[sample_key]}"
                )
                break
        completions = [record.get("completion_time") for record in members]
        if completions != sorted(completions):
            errors.append(f"{batch_id} 完成时间未按检测顺序递增")
        completion_anchor = max(record["application_time"] for record in members)
        first_delay = (min(completions) - completion_anchor).total_seconds()
        if not 1200 <= first_delay <= 1380:
            errors.append(f"{batch_id} 首条完成延迟 {first_delay} 秒，不在 20-23 分钟")
        cadence = int(members[0].get("result_interval_seconds") or 0)
        for left, right in zip(completions, completions[1:]):
            if (right - left).total_seconds() != cadence:
                errors.append(f"{batch_id} 完成时间未按 {cadence} 秒节拍递增")
                break
        first_application = min(record["application_time"] for record in members)
        if previous_completion is not None:
            gap = (first_application - previous_completion).total_seconds()
            if not 300 <= gap <= 600:
                errors.append(f"{batch_id} 与上一轮间隔 {gap} 秒，不在 5-10 分钟")
        previous_completion = max(completions)
    return {
        "status": "blocked" if errors else "passed",
        "application_batch_count": len(ordered),
        "errors": errors,
    }


def audit_schedule_output_order(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Block tables whose row order runs backward relative to their schedule."""
    errors: list[str] = []
    for field, label in (("application_time", "申请时间"), ("completion_time", "完成时间")):
        previous: datetime | None = None
        for row_number, record in enumerate(records, 1):
            current = record.get(field)
            if not isinstance(current, datetime):
                errors.append(f"第 {row_number} 行缺少有效{label}")
                continue
            if previous is not None and current < previous:
                errors.append(
                    f"第 {row_number} 行{label} {current.isoformat(sep=' ')} "
                    f"早于上一行 {previous.isoformat(sep=' ')}"
                )
            previous = current
    return {"status": "blocked" if errors else "passed", "errors": errors}


def assert_schedule_output_order(records: list[dict[str, Any]]) -> None:
    audit = audit_schedule_output_order(records)
    if audit["status"] != "passed":
        raise ValueError(f"输出行顺序与调度顺序不一致：{audit['errors']}")


def schedule_anticoagulant_records(
    records: list[dict[str, Any]],
    start: datetime,
    instrument_model: str = "i2910",
    random_seed: str = "",
    batch_id_prefix: str = "anticoagulant-application",
) -> None:
    """Schedule an anticoagulant run using the shared QC/type rule.

    Records must carry ``is_qc`` and ``context`` (sample type). The instrument
    start anchors the first QC application; its recorded end is intentionally
    not used as a hard upper bound. Sample numbering is reset by context while
    serial ordering remains global.
    """
    if not records:
        return
    qc = [record for record in records if record.get("is_qc")]
    samples = [record for record in records if not record.get("is_qc")]
    assign_physical_sample_numbers(qc)
    type_order: list[str] = []
    for record in samples:
        context = str(record.get("context", "")).strip()
        if context not in type_order:
            type_order.append(context)
    for context in type_order:
        members = [record for record in samples if str(record.get("context", "")).strip() == context]
        assign_physical_sample_numbers(members)
    ordered = qc + [
        record for context in type_order for record in samples
        if str(record.get("context", "")).strip() == context
    ]
    records[:] = ordered
    previous_type: str | None = None
    for index, record in enumerate(records, 1):
        record.pop("force_new_application_before", None)
        key = physical_sample_key(record, index)
        record["physical_sample_key"] = key
        is_qc = record in qc
        sample_type = "__qc__" if is_qc else str(record.get("context", "")).strip()
        # The first sample type may share QC's capacity-limited round. Later
        # sample-type changes create real application rounds.
        if not is_qc and previous_type not in (None, "__qc__", sample_type):
            record["force_new_application_before"] = True
        if not is_qc:
            previous_type = sample_type
        elif previous_type is None:
            previous_type = "__qc__"
    schedule_application_batches(
        records,
        start,
        instrument_model=instrument_model,
        random_seed=random_seed or f"anticoagulant|{start.isoformat()}",
        batch_id_prefix=batch_id_prefix,
    )


def normalize_header(value: Any) -> str:
    return re.sub(r"\s+", "", str(value or "")).strip()


def column_index(column: str) -> int:
    result = 0
    for char in column:
        result = result * 26 + ord(char) - 64
    return result


def header_map(rows: dict[int, dict[str, Any]], header: int) -> dict[str, str]:
    return {
        normalize_header(value): column
        for column, value in rows[header].items()
        if normalize_header(value)
    }


def import_sheet_for(sort_sheet: str) -> str:
    if sort_sheet.endswith("排序表"):
        return f"{sort_sheet[:-3]}导入表"
    if sort_sheet.endswith("序号排序"):
        return f"{sort_sheet[:-4]}导入表"
    if sort_sheet.endswith("排序"):
        return f"{sort_sheet[:-2]}导入表"
    raise ValueError(f"不是排序表名称：{sort_sheet}")


def sorting_sheets(reader: TencentXlsxReader) -> list[str]:
    return [
        name for name in reader.sheets
        if name.endswith("排序") or name.endswith("排序表")
    ]


def logical_column(mapping: dict[str, str], field: str) -> tuple[str | None, str | None]:
    normalized = normalize_header(field)
    if normalized in mapping:
        return mapping[normalized], None
    if normalized == "校准品批号" and "质控品批号" in mapping:
        return mapping["质控品批号"], "质控品批号"
    return None, None


def populated_rows(rows: dict[int, dict[str, Any]], header: int) -> list[tuple[int, dict[str, Any]]]:
    return [
        (number, row) for number, row in sorted(rows.items())
        if number > header and row.get("A", "") != ""
    ]


def comparable(value: Any, field: str) -> str:
    if field in TIME_FIELDS:
        parsed = excel_datetime(value)
        if parsed:
            return parsed.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value or "").strip()


def is_blank(value: Any) -> bool:
    return value is None or str(value).strip() == ""


def canonicalize_sort_rows(
    reader: TencentXlsxReader, sheet: str
) -> tuple[int, list[dict[str, Any]], dict[str, Any]]:
    rows = reader.rows(sheet)
    header = find_header(rows)
    mapping = header_map(rows, header)
    required_sort = [
        "序号", "编号", "批次", "项目名称", "样品编号", "结果", "单位", "发光值",
        "试剂批号", "校准品批号", "申请时间", "完成时间", "校准时间",
    ]
    missing = [field for field in required_sort if logical_column(mapping, field)[0] is None]
    context_fields = [
        (name, column) for name, column in mapping.items()
        if column == "E" and name not in FIELD_TO_KEY
    ]
    if missing:
        raise ValueError(f"{sheet} 缺少排序字段：{missing}")
    records = []
    aliases = []
    for number, row in populated_rows(rows, header):
        record: dict[str, Any] = {
            "source_sheet": sheet,
            "source_row": number,
            "context_name": context_fields[0][0] if context_fields else normalize_header(rows[header].get("E", "")),
            "context": row.get("E", ""),
        }
        for field in required_sort:
            column, alias = logical_column(mapping, field)
            if alias:
                aliases.append({"expected": field, "actual": alias, "column": column})
            key = FIELD_TO_KEY[field]
            value = row.get(column, "") if column else ""
            if field in TIME_FIELDS:
                value = excel_datetime(value)
            record[key] = value
        for field in ("X值", "Y值"):
            column, _ = logical_column(mapping, field)
            if column:
                record[FIELD_TO_KEY[field]] = row.get(column, "")
        records.append(record)
    metadata = {
        "header_row": header,
        "header_map": mapping,
        "context_header": records[0]["context_name"] if records else normalize_header(rows[header].get("E", "")),
        "aliases": list({json.dumps(item, ensure_ascii=False, sort_keys=True): item for item in aliases}.values()),
    }
    return header, records, metadata


def audit_sort_import_pair(reader: TencentXlsxReader, sort_sheet: str) -> dict[str, Any]:
    import_sheet = import_sheet_for(sort_sheet)
    if import_sheet not in reader.sheets:
        return {
            "sort_sheet": sort_sheet,
            "import_sheet": import_sheet,
            "status": "blocked",
            "errors": ["缺少对应导入表"],
        }
    sort_rows = reader.rows(sort_sheet)
    import_rows = reader.rows(import_sheet)
    sort_header = find_header(sort_rows)
    import_header = find_header(import_rows)
    sort_map = header_map(sort_rows, sort_header)
    import_map = header_map(import_rows, import_header)
    errors = []
    aliases = []
    mapping: dict[str, dict[str, str]] = {}
    for field in IMPORT_FIELDS:
        sort_column, alias = logical_column(sort_map, field)
        import_column, _ = logical_column(import_map, field)
        if not sort_column:
            errors.append(f"排序表缺少字段：{field}")
        if not import_column:
            errors.append(f"导入表缺少字段：{field}")
        if sort_column and import_column:
            mapping[field] = {"sort": sort_column, "import": import_column}
        if alias:
            aliases.append({"expected": field, "actual": alias, "column": sort_column})
    sort_data = populated_rows(sort_rows, sort_header)
    import_data = populated_rows(import_rows, import_header)
    if len(sort_data) != len(import_data):
        errors.append(f"排序/导入行数不一致：{len(sort_data)}/{len(import_data)}")
    mismatches = []
    if not errors:
        for index, ((sort_number, sort_row), (import_number, import_row)) in enumerate(
            zip(sort_data, import_data), 1
        ):
            for field, columns in mapping.items():
                left = comparable(sort_row.get(columns["sort"], ""), field)
                right = comparable(import_row.get(columns["import"], ""), field)
                if left != right:
                    mismatches.append({
                        "data_index": index,
                        "sort_row": sort_number,
                        "import_row": import_number,
                        "field": field,
                        "sort_value": left,
                        "import_value": right,
                    })
    aux = {
        field: sort_map[field]
        for field in ("X值", "Y值")
        if field in sort_map
    }
    aux_mismatches: dict[str, int] = {}
    aux_population: dict[str, dict[str, int]] = {}
    if aux:
        result_column, _ = logical_column(sort_map, "结果")
        emission_column, _ = logical_column(sort_map, "发光值")
        comparisons = {
            "X值": (result_column, "结果"),
            "Y值": (emission_column, "发光值"),
        }
        for auxiliary, (delivery_column, delivery_field) in comparisons.items():
            if auxiliary not in aux:
                continue
            populated = [
                row for _, row in sort_data
                if not is_blank(row.get(aux[auxiliary], ""))
            ]
            auxiliary_mismatches = sum(
                comparable(row.get(aux[auxiliary], ""), delivery_field)
                != comparable(row.get(delivery_column, ""), delivery_field)
                for row in populated
            )
            aux_population[auxiliary] = {
                "total_rows": len(sort_data),
                "nonempty_rows": len(populated),
                "blank_rows": len(sort_data) - len(populated),
                "mismatch_on_nonempty_rows": auxiliary_mismatches,
            }
            aux_mismatches[f"{auxiliary}_vs_{delivery_field}"] = auxiliary_mismatches
    return {
        "sort_sheet": sort_sheet,
        "import_sheet": import_sheet,
        "status": "blocked" if errors or mismatches else "passed",
        "sort_header_row": sort_header,
        "import_header_row": import_header,
        "sort_rows": len(sort_data),
        "import_rows": len(import_data),
        "mapping": mapping,
        "mapping_mismatch_count": len(mismatches),
        "mapping_mismatch_examples": mismatches[:20],
        "aliases": aliases,
        "context_header": normalize_header(sort_rows[sort_header].get("E", "")),
        "aux_columns": aux,
        "aux_population": aux_population,
        "aux_mismatches": aux_mismatches,
        "errors": errors,
    }


def audit_project_contract(reader: TencentXlsxReader) -> dict[str, Any]:
    pairs = [audit_sort_import_pair(reader, sheet) for sheet in sorting_sheets(reader)]
    calibration_times: dict[str, set[str]] = defaultdict(set)
    invalid_calibration_times = []
    curve_date_after_detection = []
    same_day_calibration_after_application = []
    for sheet in sorting_sheets(reader):
        try:
            _, records, _ = canonicalize_sort_rows(reader, sheet)
        except ValueError as error:
            invalid_calibration_times.append({"sheet": sheet, "error": str(error)})
            continue
        for record in records:
            calibration = record["calibration_time"]
            application = record["application_time"]
            if not calibration:
                invalid_calibration_times.append({"sheet": sheet, "row": record["source_row"], "error": "校准时间缺失"})
                continue
            calibration_times[calibration.date().isoformat()].add(calibration.strftime("%H:%M:%S"))
            if not (calibration.hour == 7 and 30 <= calibration.minute <= 59):
                invalid_calibration_times.append({"sheet": sheet, "row": record["source_row"], "value": str(calibration)})
            if application and calibration.date() > application.date():
                curve_date_after_detection.append({"sheet": sheet, "row": record["source_row"]})
            elif application and calibration > application:
                same_day_calibration_after_application.append({
                    "sheet": sheet,
                    "row": record["source_row"],
                    "application_time": str(application),
                    "calibration_time": str(calibration),
                })
    conflicts = {
        date: sorted(values) for date, values in calibration_times.items() if len(values) != 1
    }
    alias_pairs = [pair for pair in pairs if pair.get("aliases")]
    aux_pairs = [pair for pair in pairs if pair.get("aux_columns")]
    return {
        "status": "blocked" if not pairs
        or any(pair["status"] != "passed" for pair in pairs)
        or conflicts or invalid_calibration_times or curve_date_after_detection else "passed",
        "sheet_count": len(reader.sheets),
        "sort_import_pair_count": len(pairs),
        "total_sort_rows": sum(pair.get("sort_rows", 0) for pair in pairs),
        "total_import_rows": sum(pair.get("import_rows", 0) for pair in pairs),
        "mapping_mismatch_count": sum(pair.get("mapping_mismatch_count", 0) for pair in pairs),
        "common_import_fields": IMPORT_FIELDS,
        "pairs_using_header_alias": [pair["sort_sheet"] for pair in alias_pairs],
        "pairs_with_auxiliary_xy": [pair["sort_sheet"] for pair in aux_pairs],
        "auxiliary_xy_warning": (
            "V/W 等辅助列不是交付映射契约；存在时也必须重新确认来源。正式回算默认使用"
            "实验适配器输出的原始结果作为 X，并以 ELISACalc 新输出作为发光值。"
        ),
        "calibration_times": {date: sorted(values) for date, values in sorted(calibration_times.items())},
        "calibration_time_conflicts": conflicts,
        "invalid_calibration_times": invalid_calibration_times[:50],
        "curve_date_after_detection": curve_date_after_detection[:50],
        "same_day_calibration_after_application_warning": same_day_calibration_after_application[:50],
        "pairs": pairs,
    }


def select_curve_date(
    curves: dict[tuple[str, str], list[tuple[float, float]]],
    reagent_lot: str,
    detection_time: datetime,
    max_age_days: int = 28,
    allow_age_overrun: bool = False,
) -> str:
    candidates = sorted(
        date for lot, date in curves
        if lot == reagent_lot and datetime.fromisoformat(date).date() <= detection_time.date()
    )
    if not candidates:
        raise ValueError(
            f"{reagent_lot} 在检测日期 {detection_time.date().isoformat()} 前没有同批次主曲线"
        )
    selected = candidates[-1]
    age_days = (detection_time.date() - datetime.fromisoformat(selected).date()).days
    if age_days > max_age_days and not allow_age_overrun:
        raise ValueError(
            f"需要用户澄清：{reagent_lot} 在检测日期 {detection_time.date().isoformat()} "
            f"最近的同批次主曲线为 {selected}，间隔 {age_days} 天，超过 {max_age_days} 天"
        )
    return selected


def build_calibration_time_map(
    dates: Iterable[str], existing: dict[str, datetime] | None = None
) -> dict[str, datetime]:
    result = dict(existing or {})
    used = {value.time() for value in result.values()}
    for date in sorted(set(dates)):
        if date in result:
            value = result[date]
            if not (value.hour == 7 and 30 <= value.minute <= 59):
                raise ValueError(f"{date} 的既有校准时间不在 07:30:00-07:59:59：{value}")
            continue
        seed = int(hashlib.sha256(date.encode("ascii")).hexdigest()[:8], 16) % 1800
        for offset in range(1800):
            total_seconds = (seed + offset) % 1800
            if total_seconds % 60 == 0:
                continue
            candidate_time = (
                datetime.combine(datetime.fromisoformat(date).date(), time(7, 30))
                + timedelta(seconds=total_seconds)
            ).time()
            if candidate_time not in used:
                result[date] = datetime.combine(datetime.fromisoformat(date).date(), candidate_time)
                used.add(candidate_time)
                break
        else:
            raise ValueError("07:30:00-07:59:59 范围内没有可用的唯一校准时间")
    return result


def assign_main_curves(
    records: list[dict[str, Any]],
    curves: dict[tuple[str, str], list[tuple[float, float]]],
    existing_times: dict[str, datetime] | None = None,
) -> dict[str, datetime]:
    selected_dates = []
    for record in records:
        detection = record.get("application_time")
        reagent_lot = str(record.get("reagent_lot", "")).strip()
        if not isinstance(detection, datetime):
            raise ValueError(f"{record.get('source_sheet')}#{record.get('source_row')} 缺少申请时间")
        date = select_curve_date(curves, reagent_lot, detection)
        record["main_curve_date"] = date
        selected_dates.append(date)
    time_map = build_calibration_time_map(selected_dates, existing_times)
    for record in records:
        record["calibration_time"] = time_map[record["main_curve_date"]]
    return time_map


def recalculate_records(
    records: list[dict[str, Any]],
    curves: dict[tuple[str, str], list[tuple[float, float]]],
    executable: Path,
    checkpoint_dir: Path,
    calculation_mode: str = "x_to_y",
) -> tuple[list[dict[str, Any]], dict[int, dict[str, Any]]]:
    if calculation_mode not in CALCULATION_MODES:
        raise ValueError(f"不支持的计算模式：{calculation_mode}")
    legacy = []
    results: dict[int, dict[str, Any]] = {}
    for index, record in enumerate(records, 1):
        source_id = int(record.get("source_id") or index)
        record["source_id"] = source_id
        mode = record.get("calculation_mode", calculation_mode)
        if mode not in CALCULATION_MODES:
            raise ValueError(
                f"{record.get('source_sheet')}#{record.get('source_row')} 计算模式无效：{mode}"
            )
        record["calculation_mode"] = mode
        if mode == "emission_passthrough":
            raw_emission = record.get("raw_emission")
            if is_blank(raw_emission):
                raise ValueError(
                    f"{record.get('source_sheet')}#{record.get('source_row')} 缺少原始 RLU"
                )
            results[source_id] = {
                "y": raw_emission,
                "raw_y": raw_emission,
                "parameters": None,
                "calculation_mode": mode,
            }
            continue
        if is_blank(record.get("result")):
            raise ValueError(
                f"{record.get('source_sheet')}#{record.get('source_row')} 缺少 ELISA 回算 X"
            )
        legacy.append({
            "__source_row__": source_id,
            "J": record["reagent_lot"],
            "N": record["calibration_time"],
            "G": record["result"],
            "V": record["result"],
        })
    if legacy:
        if sha256(executable) != EXPECTED_SHA256:
            raise ValueError("ELISACalc.exe SHA-256 校验失败")
        results.update(run_elisa_groups(legacy, curves, executable, checkpoint_dir, True))
    if len(results) != len(records):
        raise ValueError(f"计算结果行数不一致：输入 {len(records)}，输出 {len(results)}")
    for record in records:
        result = results[int(record["source_id"])]
        record["emission"] = result["y"]
        record["raw_y"] = result["raw_y"]
        record["fit_parameters"] = result["parameters"]
        if record["calculation_mode"] == "emission_passthrough":
            record["recalculation_source"] = "原始页 RLU 直通"
            record["model"] = "不拟合；原始 RLU 直接写入发光值"
        else:
            record["recalculation_source"] = "ELISACalc.exe GUI"
            record["model"] = "Logistic曲线拟合 (四参数); X不转换; Y对数(10为底)"
    return records, results


def import_values(record: dict[str, Any], headers: list[str] | None = None) -> list[Any]:
    fields = headers or IMPORT_FIELDS
    values = []
    for field in fields:
        key = FIELD_TO_KEY.get(normalize_header(field))
        if not key:
            raise ValueError(f"导入模板包含未支持字段：{field}")
        value = record.get(key, "")
        if field in TIME_FIELDS:
            if not isinstance(value, datetime):
                raise ValueError(f"{field} 缺少有效时间：{value!r}")
            value = value.strftime("%Y-%m-%d %H:%M:%S")
        values.append(value)
    return values


def common_contract() -> dict[str, Any]:
    return {
        "version": 3,
        "normalized_record_required": [
            "serial", "number", "batch_label", "project", "context_name", "context",
            "sample_id", "result", "unit", "reagent_lot", "calibrator_lot",
            "physical_sample_key", "application_batch_id", "application_segment_id",
            "application_time", "completion_time", "source_sheet", "source_row",
        ],
        "sort_to_import": {field: FIELD_TO_KEY[field] for field in IMPORT_FIELDS},
        "sort_only_fields": ["批次", "E列实验专属字段", "样品编号"],
        "accepted_aliases": {"校准品批号": ["质控品批号"]},
        "curve_selection": "同试剂批号、日期不晚于检测日期、取最近一条",
        "calibration_time": "同一主曲线日期全项目唯一，07:30:00-07:59:59",
        "elisa": {
            "model": "Logistic曲线拟合 (四参数)",
            "x_transform": "不转换",
            "y_transform": "对数(10为底)",
            "group_by": ["reagent_lot", "main_curve_date"],
            "checkpoint": "每组成功立即落盘，签名一致才复用",
            "software_sha256": EXPECTED_SHA256,
        },
        "calculation_modes": {
            "x_to_y": "默认：原始结果作为 X，经 ELISACalc 四参数/Y-log10 回算发光值",
            "emission_passthrough": "例外：原始页 RLU 直接写入发光值，结果可留空",
        },
        "auxiliary_xy_policy": "不得默认信任；正式流程用实验适配器的 result 重新回算 emission",
        "default_output_templates": {
            "sorting": [
                "序号", "编号", "批次", "项目名称", "E列实验专属字段", "样品编号", "结果",
                "单位", "发光值", "试剂批号", "校准品批号", "申请时间", "完成时间", "校准时间",
            ],
            "import": IMPORT_FIELDS,
        },
        "instrument_time_policy": "仪器记录开始时间作为首条申请锚点；结束时间仅供参考，不截断逻辑完成时间",
        "header_metadata_policy": "项目名称、单位和批号允许表头填写一次，适配器记录来源并向区段传播；冲突阻断",
        "numbering_policy": "普通重复检测按物理样本共享编号；仅均匀性分析逐次独立编号",
        "logical_order_policy": "实验日期→实验阶段/实验块→批次→时间点→样本类型/样品→重复检测；输出行与调度顺序一致且时间不得倒退",
        "application_schedule": {
            "i2910_capacity_physical_samples": 60,
            "within_round_changed_repeat_count_seconds": 10,
            "between_rounds_after_last_completion_minutes": [5, 10],
            "first_result_after_last_application_segment_minutes": [20, 23],
            "result_interval_seconds": {"i2910": 18, "i1910": 30},
            "random_policy": "SHA-256 稳定种子生成并写入追溯",
        },
        "anticoagulant_schedule": "质控在前且可与第一样本类型共用容量允许的首轮；后续按样本类型边界和物理样本容量拆轮；样本类型内编号从 1 重置",
    }
