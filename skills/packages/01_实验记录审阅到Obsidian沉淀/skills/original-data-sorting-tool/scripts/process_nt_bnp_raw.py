#!/usr/bin/env python3
"""Generate NT-proBNP sorting/import tables from the raw Tencent workbook.

The source workbook is read through ``TencentXlsxReader`` and is never modified.
The three result sheets are independent experiments; summary statistics are only
used for structural checks and are never emitted as detection records.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from collections import defaultdict
from datetime import datetime, date, time
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from process_calibration_qc import (
    EXPECTED_SHA256,
    TencentXlsxReader,
    extract_curve_groups,
    excel_datetime,
    sha256,
)
from elisa_gui_adapter import ElisaGui
from audit_raw_to_deliverable_coverage import excel_copy
from common_experiment_pipeline import (
    assign_physical_sample_numbers,
    assert_schedule_output_order,
    audit_application_schedule,
    logical_sort_records,
    normalize_batch_identity,
    physical_sample_key,
    schedule_anticoagulant_records,
    schedule_application_batches,
    build_calibration_time_map,
)


SORT_HEADERS = [
    "序号", "编号", "批次", "项目名称", "时间点", "样品编号", "结果",
    "单位", "发光值", "试剂批号", "校准品批号", "申请时间", "完成时间", "校准时间",
]
IMPORT_HEADERS = [
    "序号", "编号", "项目名称", "结果", "单位", "发光值", "试剂批号",
    "校准品批号", "申请时间", "完成时间", "校准时间",
]


def text(value: Any) -> str:
    return re.sub(r"\s+", "", str(value or "")).replace("℃", "°C")


def detect_project_name(rows: dict[int, dict[str, Any]]) -> str:
    """Read the assay name from source metadata instead of project constants."""
    for row in rows.values():
        for value in row.values():
            raw = str(value or "").replace("\xa0", " ")
            match = re.search(r"试剂盒名称[：:]\s*(.+?)(?:检测试剂盒|（|\(|$)", raw)
            if match:
                name = re.sub(r"\s+", "", match.group(1))
                if name:
                    return name
            if re.search(r"^试剂[：:]", raw):
                project_match = re.search(r"[（(]([A-Za-z][A-Za-z0-9-]*)[）)]", raw)
                if project_match:
                    return project_match.group(1)
    for row in rows.values():
        for value in row.values():
            candidate = text(value)
            if candidate and len(candidate) < 80 and re.search(r"[A-Za-z]{2,}", candidate):
                if not any(token in candidate for token in ("批号", "试剂", "仪器", "使用稳定性")):
                    return candidate
    raise ValueError("无法从原始页元数据识别项目名称")


def parse_lots(rows: dict[int, dict[str, Any]]) -> dict[str, str]:
    found: list[str] = []
    for row in rows.values():
        for value in row.values():
            found.extend(re.findall(r"[A-Z]{1,4}\d{4,}", str(value or ""), flags=re.I))
    unique = list(dict.fromkeys(v.upper() for v in found))
    if len(unique) < 3:
        raise ValueError(f"无法识别三批试剂批号：{unique}")
    return {f"批次{i + 1}": lot for i, lot in enumerate(unique[:3])}


def norm_point(value: Any) -> str:
    s = text(value).replace("第", "").replace("试验结果", "").replace("个月", "月")
    s = s.replace("冻融前", "冻融0次")
    m = re.fullmatch(r"(\d+)h", s, re.I)
    if m:
        return f"{int(m.group(1))}h"
    m = re.fullmatch(r"(\d+)月", s)
    if m:
        return f"{int(m.group(1))}月"
    m = re.fullmatch(r"冻融(\d+)次", s)
    if m:
        return "冻融前" if m.group(1) == "0" else f"冻融{int(m.group(1))}次"
    return s


def numeric(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} 不是数值：{value!r}")
    return float(value)


def new_record(kind: str, project: str, point: str, batch: str, lot: str,
               sample: str, result: float, source_sheet: str, source_cell: str,
               section: str, source_row: int) -> dict[str, Any]:
    return {
        "kind": kind, "project": project, "project_display_name": project.split("校准品")[0].split("质控品")[0].split("样本抗凝剂")[0],
        "timepoint": point, "batch": batch,
        "lot": lot, "sample": sample, "result": result,
        "unit": "pg/mL", "source_sheet": source_sheet, "source_cell": source_cell,
        "section": section, "context": section, "source_row": source_row,
    }


def stability_mapping(rows: dict[int, dict[str, Any]], result_row: int, kind: str) -> list[tuple[str, str, str]]:
    """Infer batch/sample columns from the nearest block headers."""
    batch_row_no = None
    for prior in range(result_row - 1, 0, -1):
        row = rows.get(prior, {})
        if sum("批次" in text(value) for value in row.values()) >= 2:
            batch_row_no = prior
            break
    if batch_row_no is None:
        raise ValueError(f"第 {result_row} 行前未找到批次表头")
    batch_row = rows[batch_row_no]
    sample_row = None
    for number in range(batch_row_no + 1, result_row):
        row = rows.get(number, {})
        strings = [text(value) for value in row.values() if isinstance(value, str) and text(value)]
        if len(strings) >= 2 and not any("靶值" in value for value in strings):
            sample_row = row
            break
    if sample_row is None:
        raise ValueError(f"第 {result_row} 行前未找到样品表头")
    batch_by_column: dict[str, str] = {}
    current = ""
    batch_index: dict[str, str] = {}
    for column in sorted(set(batch_row) | set(sample_row), key=lambda c: (len(c), c)):
        value = text(batch_row.get(column, ""))
        if "批次" in value:
            if value not in batch_index:
                batch_index[value] = f"批次{len(batch_index) + 1}"
            current = batch_index[value]
        if current:
            batch_by_column[column] = current
    result = []
    for column, value in sample_row.items():
        sample = text(value)
        if sample and column in batch_by_column:
            result.append((column, batch_by_column[column], sample))
    if not result:
        raise ValueError(f"第 {result_row} 行前未识别批次/样品列")
    return result


def parse_stability(rows: dict[int, dict[str, Any]], lots: dict[str, str],
                    sheet: str, kind: str, project_name: str) -> list[dict[str, Any]]:
    """Parse short-term, -20 C and freeze-thaw 3-replicate blocks."""
    records: list[dict[str, Any]] = []
    for row_no, row in sorted(rows.items()):
        label = text(row.get("A", ""))
        if "试验结果" not in label:
            continue
        point = norm_point(label)
        if not (re.fullmatch(r"\d+h", point) or re.fullmatch(r"\d+月", point)
                or point in {"冻融前", "冻融1次", "冻融2次"}):
            continue
        freeze = point.startswith("冻融")
        mapping = stability_mapping(rows, row_no, kind)
        section = "短期稳定性" if point.endswith("h") else (
            "冻融稳定性" if freeze else "-20℃稳定性")
        for repeat in range(3):
            measure = rows.get(row_no + repeat, {})
            for col, batch_name, sample in mapping:
                if col not in measure or measure.get(col, "") in ("", None):
                    continue
                value = numeric(measure.get(col, ""), f"{sheet}!{col}{row_no + repeat}")
                records.append(new_record(
                    kind, f"{project_name}{'校准品' if kind == 'calibration' else '质控品'}使用稳定性",
                    point, batch_name, lots[batch_name], sample, value, sheet,
                    f"{col}{row_no + repeat}", section, row_no + repeat,
                ))
    return records


def parse_accuracy(rows: dict[int, dict[str, Any]], lots: dict[str, str], project_name: str) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for row_no, row in sorted(rows.items()):
        point = text(row.get("A", ""))
        if not re.fullmatch(r"\d+\s*h", point, flags=re.I) or text(row.get("B", "")) != "实测1":
            continue
        point = norm_point(point)
        header_row_no = next(
            (prior for prior in range(row_no - 1, 0, -1)
             if sum("批次" in text(value) for value in rows.get(prior, {}).values()) >= 3),
            None,
        )
        if header_row_no is None:
            raise ValueError(f"校准品正确度第 {row_no} 行前未找到批次表头")
        header = rows[header_row_no]
        sample_header = rows.get(header_row_no - 1, {})
        test_columns = [column for column, value in row.items() if text(value) == "实测1"]
        mapping: list[tuple[str, str, str]] = []
        ordered = sorted(row, key=lambda c: (len(c), c))
        for test_column in test_columns:
            sample = text(sample_header.get(test_column, "")) or f"参考品{len(mapping) + 1}"
            start = ordered.index(test_column) + 1
            next_tests = [ordered.index(c) for c in test_columns if ordered.index(c) > ordered.index(test_column)]
            stop = min(next_tests) if next_tests else len(ordered)
            batch_index = 0
            for column in ordered[start:stop]:
                if "批次" not in text(header.get(column, "")):
                    continue
                batch_index += 1
                mapping.append((column, f"批次{batch_index}", sample))
        if not mapping:
            raise ValueError(f"校准品正确度第 {row_no} 行未识别参考品/批次列")
        for repeat in range(3):
            measure = rows.get(row_no + repeat, {})
            if text(measure.get("B", "")) != f"实测{repeat + 1}":
                raise ValueError(f"校准品正确度区段 {row_no + repeat} 重复标记异常")
            for col, batch_name, sample in mapping:
                value = numeric(measure.get(col, ""), f"校准品!{col}{row_no + repeat}")
                records.append(new_record(
                    "calibration", f"{project_name}校准品正确度", point, batch_name,
                    lots[batch_name], sample, value, "校准品", f"{col}{row_no + repeat}",
                    "正确度", row_no + repeat,
                ))
    return records


def parse_anticoagulant(rows: dict[int, dict[str, Any]], lot: str, project_name: str) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    header_row = next((number for number, row in sorted(rows.items()) if text(row.get("A", "")) == "样本编号"), None)
    if header_row is None:
        raise ValueError("抗凝剂源表缺少‘样本编号’表头")
    headers = []
    header = rows[header_row]
    columns = sorted(header, key=lambda c: (len(c), c))
    for index, id_col in enumerate(columns):
        label = text(header.get(id_col, ""))
        if not label or "样本编号" not in label:
            continue
        value_col = columns[index + 1] if index + 1 < len(columns) else None
        if not value_col:
            continue
        matrix = re.sub(r"[（(].*?[）)]", "", text(header.get(value_col, ""))).strip()
        if not matrix:
            matrix = f"样本类型{len(headers) + 1}"
        headers.append((id_col, value_col, matrix))
    qc_header_row = next((number for number, row in sorted(rows.items()) if text(row.get("A", "")) == "质控品"), None)
    if qc_header_row is not None:
        qc_header = rows[qc_header_row]
        qc_value_col = next((column for column, value in qc_header.items() if "实际测值" in text(value)), None)
        if qc_value_col:
            for row_no in range(qc_header_row + 1, header_row):
                row = rows.get(row_no, {})
                sample = text(row.get("A", ""))
                if not sample.startswith("质控品"):
                    continue
                records.append({
                    **new_record("anticoagulant", f"{project_name}样本抗凝剂研究", "质控", "批次1", lot,
                                  sample.replace("质控品", ""), numeric(row.get(qc_value_col, ""), f"样本抗凝剂!{qc_value_col}{row_no}"),
                                  "样本抗凝剂", f"{qc_value_col}{row_no}", "质控", row_no),
                    "is_qc": True,
                })
    for row_no in range(1, max(rows) + 1):
        row = rows.get(row_no, {})
        if not re.fullmatch(r"(?:OO|P|Q|R|S)\d+", text(row.get("A", ""))):
            continue
        for id_col, value_col, matrix in headers:
            sample_id = text(row.get(id_col, ""))
            if not sample_id:
                continue
            value = numeric(row.get(value_col, ""), f"样本抗凝剂!{value_col}{row_no}")
            records.append(new_record(
                "anticoagulant", f"{project_name}样本抗凝剂研究", matrix, "批次1", lot,
                sample_id, value, "样本抗凝剂", f"{value_col}{row_no}", matrix, row_no,
            ))
    return records


def parse_instrument(rows: dict[int, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    events: dict[str, dict[str, Any]] = {}
    for row_no, row in sorted(rows.items()):
        work = text(row.get("B", ""))
        if not work or not isinstance(row.get("A"), (int, float)):
            continue
        raw_range = text(row.get("C", "")).replace("：", ":")
        m = re.fullmatch(r"(\d{1,2}:\d{2})~(\d{1,2}:\d{2})", raw_range)
        if not m:
            continue
        def parse_clock(value: str) -> time:
            hour, minute = (int(part) for part in value.split(":"))
            return time(hour, minute)
        events[work] = {
            "date": excel_datetime(row["A"]).date(),
            "start": datetime.combine(excel_datetime(row["A"]).date(), parse_clock(m.group(1))),
            "end": datetime.combine(excel_datetime(row["A"]).date(), parse_clock(m.group(2))),
            "source_row": row_no, "operator": row.get("D", ""),
        }
    return events


def choose_event(events: dict[str, dict[str, Any]], point: str, kind: str, project_name: str) -> dict[str, Any]:
    def find_event(fragment: str, month: str | None = None) -> tuple[str, dict[str, Any]] | None:
        candidates = []
        for key, value in events.items():
            if fragment not in key:
                continue
            if project_name and project_name not in key:
                continue
            if month is not None and f"（{month}）" not in key and f"({month})" not in key:
                continue
            if month is None and re.search(r"[（(]\d+月[）)]", key):
                continue
            candidates.append((key, value))
        if not candidates:
            return None
        return candidates[0]
    if kind == "anticoagulant":
        found = find_event("样本抗凝剂")
    elif point.endswith("月") and point != "0月":
        found = find_event("校准品质控品使用稳定性", point)
    else:
        found = find_event("校准品质控品使用稳定性")
    if not found:
        raise ValueError(f"仪器使用时间缺少事件：{project_name}/{kind}/{point}")
    return found[1]


def curve_for(curves: dict[tuple[str, str], list[tuple[float, float]]], lot: str,
              detection_date: date) -> tuple[date, list[tuple[float, float]]]:
    candidates = []
    for (batch, day), points in curves.items():
        if batch == lot and date.fromisoformat(day) <= detection_date:
            candidates.append((date.fromisoformat(day), points))
    if not candidates:
        raise ValueError(f"{lot} 在 {detection_date} 前没有有效主曲线")
    return max(candidates, key=lambda x: x[0])


def parse_curve_date_overrides(values: list[str] | None) -> dict[date, datetime]:
    """Parse explicit project corrections as SOURCE_DATE=TARGET_DATETIME."""
    overrides: dict[date, datetime] = {}
    for value in values or []:
        if "=" not in value:
            raise ValueError(f"主曲线日期覆盖格式错误：{value!r}")
        source_text, target_text = (part.strip() for part in value.split("=", 1))
        source = date.fromisoformat(source_text)
        target = datetime.fromisoformat(target_text)
        if source in overrides and overrides[source] != target:
            raise ValueError(f"主曲线日期覆盖冲突：{source}")
        overrides[source] = target
    return overrides


def round_emission(value: float) -> int:
    return int(Decimal(str(value)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def schedule(records: list[dict[str, Any]], events: dict[str, dict[str, Any]]) -> None:
    by_event: dict[tuple[str, date], list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        event = choose_event(events, record["timepoint"], record["kind"], record["project"].split("校准品")[0].split("质控品")[0].split("样本抗凝剂")[0])
        record["event_key"] = next(k for k, v in events.items() if v is event)
        record["event_date"] = event["date"]
        record["detection_date"] = event["date"]
        record["batch_identity"] = normalize_batch_identity(record.get("batch"))
        by_event[(record["event_key"], event["date"])].append(record)
    ordered_events = sorted(by_event.items(), key=lambda item: (item[0][1], item[0][0]))
    for event_index, ((_, _), members) in enumerate(ordered_events, 1):
        event = events[members[0]["event_key"]]
        if any(r["kind"] == "anticoagulant" for r in members):
            schedule_anticoagulant_records(
                members,
                event["start"],
                instrument_model="i2910",
                random_seed=f"{members[0]['event_key']}|{event['date'].isoformat()}",
                batch_id_prefix=f"event-{event_index:03d}-anticoagulant",
            )
            scheduled = members
        else:
            calibration = logical_sort_records(
                [record for record in members if record["kind"] == "calibration"],
                inplace=False,
            )
            quality_control = logical_sort_records(
                [record for record in members if record["kind"] == "qc"],
                inplace=False,
            )
            other = logical_sort_records(
                [record for record in members if record["kind"] not in {"calibration", "qc"}],
                inplace=False,
            )

            for group in (calibration, quality_control, other):
                if not group:
                    continue
                assign_physical_sample_numbers(
                    group,
                    reset_key=lambda record: normalize_batch_identity(record.get("batch")),
                )
                previous_batch = None
                for index, record in enumerate(group, 1):
                    record.pop("force_new_application_before", None)
                    sample_key = physical_sample_key(record, index)
                    record["physical_sample_key"] = sample_key
                    batch = normalize_batch_identity(record.get("batch"))
                    if previous_batch is not None and batch != previous_batch:
                        record["force_new_application_before"] = True
                    previous_batch = batch

            # This dependency is deliberately limited to the paired
            # calibration/QC experiment. Other experiment blocks are not
            # automatically ordered behind calibration.
            if calibration and quality_control:
                quality_control[0]["force_new_application_before"] = True
            scheduled = calibration + quality_control + other
            schedule_application_batches(
                scheduled,
                event["start"],
                instrument_model="i2910",
                random_seed=f"{members[0]['event_key']}|{event['date'].isoformat()}",
                batch_id_prefix=f"event-{event_index:03d}-application",
            )
        for local_order, record in enumerate(scheduled, 1):
            record["schedule_order_in_event"] = local_order

    chronological = sorted(
        records,
        key=lambda record: (
            record["event_date"], record["application_time"],
            record["completion_time"], record.get("schedule_order_in_event", 0),
        ),
    )
    for output_order, record in enumerate(chronological, 1):
        record["schedule_output_order"] = output_order


def run_elisa(records: list[dict[str, Any]], curves: dict[tuple[str, str], list[tuple[float, float]]],
              exe: Path, checkpoint: Path) -> list[dict[str, Any]]:
    checkpoint.mkdir(parents=True, exist_ok=True)
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        grouped[(record["lot"], record["curve_date"].isoformat())].append(record)
    output: dict[tuple[str, str, float], tuple[float, int, dict[str, Any], str]] = {}
    trace_groups: list[dict[str, Any]] = []
    for (lot, day), members in sorted(grouped.items()):
        points = curves[(lot, day)]
        xs = list(dict.fromkeys(float(r["result"]) for r in members))
        signature = hashlib.sha256(json.dumps({"sha": EXPECTED_SHA256, "lot": lot,
            "day": day, "points": points, "xs": xs, "model": "4PL;X raw;Y log10"},
            ensure_ascii=False, sort_keys=True).encode()).hexdigest()
        path = checkpoint / f"{lot}_{day}.json"
        payload = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
        if not payload or payload.get("signature") != signature or payload.get("status") != "success":
            last = None
            for attempt in (1, 2):
                try:
                    with ElisaGui(exe) as app:
                        app.fit(points)
                        equation, params = app.equation_report()
                        raw, copied = app.calculate_y_batch(xs)
                    payload = {"status": "success", "signature": signature, "lot": lot,
                               "curve_date": day, "x_values": xs, "raw_y": raw,
                               "rounded_y": [round_emission(v) for v in raw],
                               "parameters": params, "equation": equation, "copied": copied,
                               "attempt": attempt}
                    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
                    break
                except Exception as exc:
                    last = repr(exc)
                    (checkpoint / f"{lot}_{day}_failed_{attempt}.json").write_text(
                        json.dumps({"status": "failed", "error": last}, ensure_ascii=False, indent=2), encoding="utf-8")
            if not payload or payload.get("status") != "success":
                raise RuntimeError(f"ELISACalc 组失败 {lot}/{day}: {last}")
        for x, raw, rounded in zip(payload["x_values"], payload["raw_y"], payload["rounded_y"]):
            output[(lot, day, float(x))] = (float(raw), int(rounded), payload["parameters"], str(path))
        trace_groups.append({"lot": lot, "curve_date": day, "rows": len(members), "checkpoint": str(path)})
    (checkpoint / "manifest.json").write_text(json.dumps({"software_sha256": EXPECTED_SHA256,
        "groups": trace_groups}, ensure_ascii=False, indent=2), encoding="utf-8")
    for record in records:
        raw, rounded, params, path = output[(record["lot"], record["curve_date"].isoformat(), float(record["result"]))]
        record["raw_y"] = raw; record["emission"] = rounded; record["fit_parameters"] = params; record["checkpoint"] = path
    return records


def style(ws, headers: list[str]) -> None:
    thin = Side(style="thin", color="B7C1CC")
    widths = {
        "序号": 8, "编号": 10, "批次": 10, "项目名称": 32,
        "时间点": 14, "样品编号": 14, "结果": 14, "单位": 10,
        "发光值": 14, "试剂批号": 14, "校准品批号": 14,
        "申请时间": 21, "完成时间": 21, "校准时间": 21,
        "实验": 42, "日期": 12, "仪器记录时间窗": 18,
        "生成申请最早": 21, "生成完成最晚": 21, "记录数": 10,
        "源单元格": 18, "检测日期": 12, "源表主曲线日期": 16,
        "主曲线日期": 14, "日期覆盖状态": 22, "主曲线批次": 14,
        "物理样本键": 42, "申请轮次": 30, "申请段": 34,
        "申请容量": 12, "首条延迟秒数": 14, "出数间隔秒数": 14,
        "时间随机种子": 42, "X值": 14, "原始Y": 16,
        "模型": 42, "拟合参数": 48, "ELISA断点": 64,
        "项目": 24, "值": 80,
    }
    wrapped_headers = {"物理样本键", "申请轮次", "申请段", "时间随机种子", "模型", "拟合参数", "ELISA断点", "值"}
    for cell in ws[1]:
        cell.font = Font(name="Microsoft YaHei", size=10, bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1F4E78")
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = Border(left=thin, right=thin, top=thin, bottom=thin)
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.font = Font(name="Microsoft YaHei", size=9)
            header = headers[cell.column - 1]
            cell.alignment = Alignment(
                horizontal="left" if header in wrapped_headers else "center",
                vertical="center",
                wrap_text=header in wrapped_headers,
            )
            cell.border = Border(left=thin, right=thin, top=thin, bottom=thin)
    for i, header in enumerate(headers, 1):
        ws.column_dimensions[get_column_letter(i)].width = widths.get(header, 14)
    ws.freeze_panes = "A2"; ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{ws.max_row}"
    ws.sheet_view.showGridLines = False


def write_tables(wb: Workbook, records: list[dict[str, Any]], sort_name: str, import_name: str) -> None:
    assert_schedule_output_order(records)
    ws = wb.create_sheet(sort_name); ws.append(SORT_HEADERS)
    for i, r in enumerate(records, 1):
        ws.append([i, r.get("number", r["sample"]), r["batch"], r.get("project_display_name", r["project"]), r["timepoint"], r["sample"], r["result"],
                   r["unit"], r["emission"], r["lot"], r.get("calibrator_lot", r["lot"]),
                   r["application_time"].strftime("%Y-%m-%d %H:%M:%S"),
                   r["completion_time"].strftime("%Y-%m-%d %H:%M:%S"),
                   r["calibration_time"].strftime("%Y-%m-%d %H:%M:%S")])
    style(ws, SORT_HEADERS)
    wi = wb.create_sheet(import_name); wi.append(IMPORT_HEADERS)
    for i, r in enumerate(records, 1):
        wi.append([i, r.get("number", r["sample"]), r.get("project_display_name", r["project"]), r["result"], r["unit"], r["emission"], r["lot"], r.get("calibrator_lot", r["lot"]),
                   r["application_time"].strftime("%Y-%m-%d %H:%M:%S"),
                   r["completion_time"].strftime("%Y-%m-%d %H:%M:%S"),
                   r["calibration_time"].strftime("%Y-%m-%d %H:%M:%S")])
    style(wi, IMPORT_HEADERS)


def _process_standard(
    source: Path,
    output: Path,
    report_path: Path | None = None,
    curve_date_overrides: dict[date, datetime] | None = None,
    allow_curve_age_overrun: bool = False,
) -> dict[str, Any]:
    if sha256(Path(__file__).parents[1] / "assets" / "ELISACalc.exe") != EXPECTED_SHA256:
        raise ValueError("ELISACalc.exe SHA-256 校验失败")
    reader = TencentXlsxReader(source)
    required = {"主曲线", "仪器使用时间", "校准品", "质控品", "样本抗凝剂"}
    missing = sorted(required - set(reader.sheets))
    if missing: raise ValueError(f"源文件缺少工作表：{missing}")
    project_name = detect_project_name(reader.rows("校准品"))
    lots = parse_lots(reader.rows("校准品"))
    if parse_lots(reader.rows("质控品")) != lots: raise ValueError("校准品/质控品批号不一致")
    events = parse_instrument(reader.rows("仪器使用时间"))
    calibration = parse_stability(reader.rows("校准品"), lots, "校准品", "calibration", project_name)
    calibration += parse_accuracy(reader.rows("校准品"), lots, project_name)
    qc = parse_stability(reader.rows("质控品"), lots, "质控品", "qc", project_name)
    anticoag = parse_anticoagulant(reader.rows("样本抗凝剂"), lots["批次1"], project_name)
    anticoag_types = list(dict.fromkeys(r["context"] for r in anticoag if not r.get("is_qc")))
    anticoag = [r for r in anticoag if r.get("is_qc")] + [
        r for context in anticoag_types for r in anticoag
        if not r.get("is_qc") and r["context"] == context
    ]
    all_records = calibration + qc + anticoag
    schedule(all_records, events)
    for group in (calibration, qc, anticoag):
        group.sort(key=lambda record: record["schedule_output_order"])
        assert_schedule_output_order(group)
    curves, _, curve_sheet = extract_curve_groups(reader, None, list(lots.values()))
    source_curves = dict(curves)
    curve_aliases: dict[tuple[str, str], list[tuple[float, float]]] = {}
    curve_date_overrides = curve_date_overrides or {}
    calibration_index: dict[str, datetime] = {}
    for r in all_records:
        event = events[r["event_key"]]
        r["detection_date"] = event["date"]
        source_cday, points = curve_for(source_curves, r["lot"], r["detection_date"])
        r["curve_source_date"] = source_cday
        override_time = curve_date_overrides.get(source_cday)
        override_applied = bool(
            override_time and override_time.date() <= r["detection_date"]
        )
        effective_cday = override_time.date() if override_applied else source_cday
        curve_age_days = (r["detection_date"] - effective_cday).days
        if curve_age_days > 28 and not allow_curve_age_overrun:
            raise ValueError(
                f"需要用户澄清：{r['lot']} 在检测日期 {r['detection_date'].isoformat()} "
                f"最近的同批次主曲线为 {effective_cday.isoformat()}，间隔 {curve_age_days} 天，超过 28 天"
            )
        r["curve_age_days"] = curve_age_days
        r["curve_date_override_status"] = (
            "applied" if override_applied
            else "skipped-before-corrected-curve" if override_time
            else "not-requested"
        )
        if effective_cday != source_cday:
            target_key = (r["lot"], effective_cday.isoformat())
            existing_points = source_curves.get(target_key) or curve_aliases.get(target_key)
            if existing_points is not None and existing_points != points:
                raise ValueError(f"主曲线日期覆盖与现有曲线冲突：{target_key}")
            curve_aliases[target_key] = points
        r["curve_date"] = effective_cday
        curve_key = effective_cday.isoformat()
        if curve_key not in calibration_index:
            calibration_index.update(build_calibration_time_map([curve_key], calibration_index))
            if (
                override_applied and override_time
                and override_time.hour == 7 and 30 <= override_time.minute <= 59
                and override_time.second != 0
            ):
                calibration_index[curve_key] = override_time
        r["calibration_time"] = calibration_index[curve_key]
    curves.update(curve_aliases)
    checkpoint = output.with_name(f"{output.stem}_ELISA断点")
    run_elisa(all_records, curves, Path(__file__).parents[1] / "assets" / "ELISACalc.exe", checkpoint)
    wb = Workbook(); wb.remove(wb.active)
    write_tables(wb, calibration, "校准品排序表", "校准品导入表")
    write_tables(wb, qc, "质控品排序表", "质控品导入表")
    write_tables(wb, anticoag, "样本抗凝剂排序表", "样本抗凝剂导入表")
    trace = wb.create_sheet("回算追溯"); trace_headers = ["实验", "源单元格", "批次", "检测日期", "源表主曲线日期", "主曲线日期", "日期覆盖状态", "主曲线批次", "物理样本键", "申请轮次", "申请段", "申请容量", "首条延迟秒数", "出数间隔秒数", "时间随机种子", "X值", "原始Y", "发光值", "模型", "拟合参数", "ELISA断点"]
    trace.append(trace_headers)
    for r in all_records:
        trace.append([r["kind"], f"{r['source_sheet']}!{r['source_cell']}", r["lot"], r["detection_date"], r["curve_source_date"], r["curve_date"], r["curve_date_override_status"], r["lot"], r["physical_sample_key"], r["application_batch_id"], r["application_segment_id"], r["application_capacity"], r["first_result_delay_seconds"], r["result_interval_seconds"], r["schedule_random_seed"], r["result"], r["raw_y"], r["emission"], "Logistic曲线拟合 (四参数); X不转换; Y对数(10为底)", json.dumps(r["fit_parameters"], ensure_ascii=False, sort_keys=True), r["checkpoint"]])
    style(trace, trace_headers)
    daily = wb.create_sheet("每日时间汇总"); daily.append(["实验", "日期", "仪器记录时间窗", "生成申请最早", "生成完成最晚", "记录数"])
    for key, event in sorted(events.items(), key=lambda x: x[1]["date"]):
        members = [r for r in all_records if r["event_key"] == key]
        if not members: continue
        daily.append([key, event["date"], f"{event['start'].strftime('%H:%M')}~{event['end'].strftime('%H:%M')}", min(r["application_time"] for r in members), max(r["completion_time"] for r in members), len(members)])
    for c in daily["B"][1:]: c.number_format = "yyyy-mm-dd"
    for row in daily.iter_rows(min_row=2, min_col=4, max_col=5):
        for c in row: c.number_format = "yyyy-mm-dd hh:mm:ss"
    style(daily, ["实验", "日期", "仪器记录时间窗", "生成申请最早", "生成完成最晚", "记录数"])
    check = wb.create_sheet("核验报告"); check.append(["项目", "值"])
    schedule_audits = {}
    for event_key in sorted({r["event_key"] for r in all_records}):
        event_records = [r for r in all_records if r["event_key"] == event_key]
        schedule_audits[event_key] = audit_application_schedule(event_records)
    blocked_schedules = {
        key: value for key, value in schedule_audits.items() if value["status"] != "passed"
    }
    if blocked_schedules:
        raise ValueError(f"申请时间核验失败：{blocked_schedules}")
    checks = [("状态", "passed"), ("源文件", str(source)), ("校准品记录数", len(calibration)), ("质控品记录数", len(qc)), ("样本抗凝剂记录数", len(anticoag)), ("主曲线工作表", curve_sheet), ("曲线组数", len(set((r["lot"], r["curve_date"]) for r in all_records))), ("申请调度核验", json.dumps(schedule_audits, ensure_ascii=False, sort_keys=True)), ("ELISA模式", "四参数 Logistic; X不转换; Y取log10"), ("统计汇总行处理", "仅核验，不生成检测记录"), ("源文件SHA256", hashlib.sha256(source.read_bytes()).hexdigest().upper())]
    for k, v in checks: check.append([k, v])
    style(check, ["项目", "值"])
    check.row_dimensions[9].height = 84
    wb.save(output)
    trace_csv = output.with_name(f"{output.stem}_回算追溯.csv")
    with trace_csv.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle); writer.writerow(trace_headers)
        for row in trace.iter_rows(min_row=2, values_only=True): writer.writerow(row)
    override_usage = {
        status: sum(r["curve_date_override_status"] == status for r in all_records)
        for status in ("applied", "skipped-before-corrected-curve", "not-requested")
    }
    report = {"status": "passed", "source": str(source), "output": str(output), "rows": {"校准品": len(calibration), "质控品": len(qc), "样本抗凝剂": len(anticoag)}, "curve_groups": len(set((r["lot"], r["curve_date"]) for r in all_records)), "curve_date_overrides": {source_day.isoformat(): target.isoformat(sep=" ") for source_day, target in curve_date_overrides.items()}, "curve_date_override_usage": override_usage, "allow_curve_age_overrun": allow_curve_age_overrun, "schedule_audits": schedule_audits, "trace": str(trace_csv), "checkpoint": str(checkpoint), "errors": []}
    (report_path or output.with_name(f"{output.stem}_核验.json")).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def process(
    source: Path,
    output: Path,
    report_path: Path | None = None,
    curve_date_overrides: dict[date, datetime] | None = None,
    allow_curve_age_overrun: bool = False,
) -> dict[str, Any]:
    working_source, temporary = excel_copy(source)
    final_report_path = report_path or output.with_name(f"{output.stem}_核验.json")
    try:
        report = _process_standard(
            working_source, output, final_report_path, curve_date_overrides,
            allow_curve_age_overrun,
        )
        if temporary:
            original_hash = hashlib.sha256(source.read_bytes()).hexdigest().upper()
            report["source"] = str(source)
            report["source_sha256"] = original_hash
            report["source_conversion"] = "腾讯封装通过 Excel COM 只读另存为临时标准 XLSX；处理后已删除临时副本"
            wb = load_workbook(output)
            check = wb["核验报告"]
            for row in check.iter_rows(min_row=2):
                if row[0].value == "源文件":
                    row[1].value = str(source)
                elif row[0].value == "源文件SHA256":
                    row[1].value = original_hash
            wb.save(output)
            final_report_path.write_text(
                json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
            )
        return report
    finally:
        if temporary:
            working_source.unlink(missing_ok=True)


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--source", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--report", type=Path)
    p.add_argument(
        "--curve-date-override",
        action="append",
        default=[],
        metavar="SOURCE_DATE=TARGET_DATETIME",
    )
    p.add_argument(
        "--allow-curve-age-overrun",
        action="store_true",
        help="仅在用户明确确认后，允许使用距检测日期超过 28 天的最近同批次主曲线",
    )
    args = p.parse_args()
    result = process(
        args.source,
        args.output,
        args.report,
        parse_curve_date_overrides(args.curve_date_override),
        args.allow_curve_age_overrun,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
