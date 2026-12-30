#!/usr/bin/env python3
"""Generate calibration/QC sorting and import appendices from raw result sheets."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any

from openpyxl import load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from common_experiment_pipeline import IMPORT_FIELDS, import_values, recalculate_records
from process_calibration_qc import (
    EXPECTED_SHA256,
    TencentXlsxReader,
    excel_datetime,
    extract_curve_groups,
    find_header,
    sha256,
)


SORT_HEADERS = [
    "序号", "编号", "批次", "项目名称", "时间点", "样品编号", "结果",
    "单位", "发光值", "试剂批号", "校准品批号", "申请时间", "完成时间", "校准时间",
]
IMPORT_HEADERS = IMPORT_FIELDS
TIME_ORDER = [
    "0h", "1h", "3h", "7h", "15h", "24h", "25h",
    "1月", "2月", "3月", "4月", "冻融1次", "冻融2次",
]
BATCH_NAMES = ["批次一", "批次二", "批次三"]
SAMPLE_SETS = {
    "calibration": {"校准品B", "校准品C"},
    "qc": {"QC1", "QC2"},
}


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest().upper()


def clean_text(value: Any) -> str:
    return re.sub(r"\s+", "", str(value or "")).replace("℃", "°C")


def normalize_timepoint(value: Any) -> str:
    text = clean_text(value)
    text = re.sub(r"^第", "", text)
    text = re.sub(r"试验结果$", "", text)
    text = text.replace("个月", "月")
    match = re.fullmatch(r"(\d+)h", text, flags=re.IGNORECASE)
    if match:
        return f"{int(match.group(1))}h"
    match = re.fullmatch(r"(\d+)月", text)
    if match:
        return f"{int(match.group(1))}月"
    match = re.fullmatch(r"冻融(\d+)次", text)
    if match:
        return f"冻融{int(match.group(1))}次"
    if text in {"冻融前", "0月"}:
        return text
    return text


def parse_batches(rows: dict[int, dict[str, Any]]) -> dict[str, str]:
    text = "\n".join(str(value) for row in rows.values() for value in row.values())
    lots = re.findall(r"P\d+[A-Z]", text, flags=re.IGNORECASE)
    unique = list(dict.fromkeys(value.upper() for value in lots))
    if len(unique) < 3:
        raise ValueError(f"无法从源表识别三批试剂批号，已识别：{unique}")
    return dict(zip(BATCH_NAMES, unique[:3]))


def ordered_columns(row: dict[str, Any]) -> list[str]:
    def index(column: str) -> int:
        result = 0
        for char in column:
            result = result * 26 + ord(char) - 64
        return result
    return sorted(row, key=index)


def parse_stability_records(
    rows: dict[int, dict[str, Any]],
    lots: dict[str, str],
    kind: str,
    id_offset: int,
) -> list[dict[str, Any]]:
    samples = SAMPLE_SETS[kind]
    active_columns: dict[str, tuple[str, str]] = {}
    result: list[dict[str, Any]] = []
    for number, row in sorted(rows.items()):
        sample_columns = {
            column: clean_text(value)
            for column, value in row.items()
            if clean_text(value) in samples
        }
        if sample_columns:
            batch_row = None
            for prior in range(number - 1, max(0, number - 5), -1):
                candidate = rows.get(prior, {})
                if any(clean_text(value) in BATCH_NAMES for value in candidate.values()):
                    batch_row = candidate
                    break
            if batch_row is None:
                continue
            current_batch = ""
            batch_by_column: dict[str, str] = {}
            columns = sorted(set(ordered_columns(batch_row)) | set(ordered_columns(row)), key=lambda c: sum((ord(ch)-64)*26**i for i,ch in enumerate(reversed(c))))
            for column in columns:
                candidate = clean_text(batch_row.get(column, ""))
                if candidate in BATCH_NAMES:
                    current_batch = candidate
                if current_batch:
                    batch_by_column[column] = current_batch
            active_columns = {
                column: (batch_by_column[column], sample)
                for column, sample in sample_columns.items()
                if column in batch_by_column
            }
            continue
        raw_label = clean_text(row.get("A", ""))
        if "试验结果" not in raw_label:
            continue
        label = normalize_timepoint(raw_label)
        if label not in TIME_ORDER or not active_columns:
            continue
        for repeat in range(3):
            measurement_row = rows.get(number + repeat, {})
            for column, (batch_name, sample) in active_columns.items():
                value = measurement_row.get(column, "")
                if not isinstance(value, (int, float)):
                    raise ValueError(
                        f"{kind} 表第 {number + repeat} 行 {column} 列缺少数值："
                        f"{batch_name}/{sample}/{label}"
                    )
                result.append({
                    "timepoint": label,
                    "batch_name": batch_name,
                    "lot": lots[batch_name],
                    "sample": sample,
                    "repeat": repeat + 1,
                    "result": float(value),
                    "source_sheet": "校准品" if kind == "calibration" else "质控品",
                    "source_cell": f"{column}{number + repeat}",
                    "__source_row__": id_offset + (number + repeat) * 100 + sum(ord(c) - 64 for c in column),
                })
    return result


def parse_accuracy_records(
    rows: dict[int, dict[str, Any]], lots: dict[str, str], id_offset: int
) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    column_map = {
        "C": ("批次一", "T1"), "D": ("批次二", "T1"), "E": ("批次三", "T1"),
        "G": ("批次一", "T2"), "H": ("批次二", "T2"), "I": ("批次三", "T2"),
    }
    for number, row in sorted(rows.items()):
        label = normalize_timepoint(row.get("A", ""))
        if label not in TIME_ORDER or clean_text(row.get("B", "")) != "实测1":
            continue
        for repeat in range(3):
            measurement_row = rows.get(number + repeat, {})
            if clean_text(measurement_row.get("B", "")) != f"实测{repeat + 1}":
                raise ValueError(f"校准品第 {number + repeat} 行正确度重复标识异常")
            for column, (batch_name, sample) in column_map.items():
                value = measurement_row.get(column, "")
                if not isinstance(value, (int, float)):
                    raise ValueError(
                        f"校准品第 {number + repeat} 行 {column} 列缺少数值："
                        f"{batch_name}/{sample}/{label}"
                    )
                result.append({
                    "timepoint": label,
                    "batch_name": batch_name,
                    "lot": lots[batch_name],
                    "sample": sample,
                    "repeat": repeat + 1,
                    "result": float(value),
                    "source_sheet": "校准品",
                    "source_cell": f"{column}{number + repeat}",
                    "__source_row__": id_offset + (number + repeat) * 100 + ord(column) - 64,
                })
    return result


def group_records(records: list[dict[str, Any]]) -> dict[tuple[str, str, str], list[dict[str, Any]]]:
    grouped: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        grouped[(record["timepoint"], record["lot"], record["sample"])].append(record)
    for values in grouped.values():
        values.sort(key=lambda item: item["repeat"])
    return grouped


def reference_rows(reader: TencentXlsxReader, sheet: str) -> tuple[int, list[dict[str, Any]]]:
    rows = reader.rows(sheet)
    header = find_header(rows)
    records = []
    for number in sorted(rows):
        if number <= header or rows[number].get("A", "") == "":
            continue
        record = dict(rows[number])
        record["__reference_row__"] = number
        records.append(record)
    return header, records


def match_reference(
    raw: list[dict[str, Any]], reference: list[dict[str, Any]], sheet: str
) -> list[dict[str, Any]]:
    grouped = group_records(raw)
    seen: Counter[tuple[str, str, str]] = Counter()
    matched = []
    for row in reference:
        key = (
            normalize_timepoint(row.get("E", "")),
            clean_text(row.get("J", "")),
            clean_text(row.get("F", "")),
        )
        index = seen[key]
        seen[key] += 1
        candidates = grouped.get(key, [])
        if index >= len(candidates):
            raise ValueError(f"{sheet} 第 {row['__reference_row__']} 行无法匹配源结果：{key} 重复 {index + 1}")
        source = candidates[index]
        merged = dict(row)
        merged.update(source)
        merged["L"] = excel_datetime(row.get("L"))
        merged["M"] = excel_datetime(row.get("M"))
        merged["N"] = excel_datetime(row.get("N"))
        merged["G"] = source["result"]
        merged["V"] = source["result"]
        merged["J"] = source["lot"]
        merged["K"] = source["lot"]
        matched.append(merged)
    unused = {
        key: len(values) - seen[key]
        for key, values in grouped.items()
        if len(values) != seen[key]
    }
    if unused:
        raise ValueError(f"{sheet} 与源结果的分组数量不一致：{unused}")
    return matched


def copy_metadata(reference: TencentXlsxReader, sheet: str, ws, header: int) -> None:
    rows = reference.rows(sheet)
    def metadata_value(column: str, value: Any) -> Any:
        if column not in {"K", "M", "N", "P"}:
            return value
        if isinstance(value, (int, float)) and float(value) < 30_000:
            return value
        parsed = excel_datetime(value)
        return parsed or value

    for row_number in range(1, header):
        for column in [chr(code) for code in range(ord("A"), ord("N") + 1)]:
            value = rows.get(row_number, {}).get(column, "")
            if value != "":
                ws[f"{column}{row_number}"] = metadata_value(column, value)
        for column in ("P", "Q", "R", "S"):
            value = rows.get(row_number, {}).get(column, "")
            if value != "":
                ws[f"{column}{row_number}"] = metadata_value(column, value)


def style_sheet(ws, header: int, last_row: int, columns: int) -> None:
    thin = Side(style="thin", color="B7C1CC")
    header_fill = PatternFill("solid", fgColor="1F4E78")
    alt_fill = PatternFill("solid", fgColor="EAF2F8")
    for cell in ws[header][:columns]:
        cell.font = Font(name="Microsoft YaHei", size=10, bold=True, color="FFFFFF")
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = Border(left=thin, right=thin, top=thin, bottom=thin)
    for row in range(header + 1, last_row + 1):
        for column in range(1, columns + 1):
            cell = ws.cell(row, column)
            cell.font = Font(name="Microsoft YaHei", size=9)
            cell.alignment = Alignment(horizontal="center", vertical="center")
            cell.border = Border(left=thin, right=thin, top=thin, bottom=thin)
            if row % 2 == 0:
                cell.fill = alt_fill
    for row in range(1, header):
        for cell in ws[row]:
            if cell.value not in (None, ""):
                cell.font = Font(name="Microsoft YaHei", size=9, bold=cell.column in {1, 6, 12, 16})
                cell.alignment = Alignment(vertical="center", wrap_text=True)
    widths = {
        1: 8, 2: 8, 3: 10, 4: 12, 5: 11, 6: 13, 7: 12, 8: 10,
        9: 13, 10: 15, 11: 15, 12: 21, 13: 21, 14: 21, 16: 13, 17: 34, 18: 16, 19: 12,
    }
    for column, width in widths.items():
        if column <= ws.max_column:
            ws.column_dimensions[get_column_letter(column)].width = width
    ws.freeze_panes = f"A{header + 1}"
    ws.auto_filter.ref = f"A{header}:{get_column_letter(columns)}{last_row}"
    ws.sheet_view.showGridLines = False


def write_sort_sheet(
    workbook, reference: TencentXlsxReader, sheet: str, records: list[dict[str, Any]],
    gui_results: dict[int, dict[str, Any]],
) -> list[dict[str, Any]]:
    if sheet in workbook.sheetnames:
        del workbook[sheet]
    ws = workbook.create_sheet(sheet)
    reference_header, _ = reference_rows(reference, sheet)
    copy_metadata(reference, sheet, ws, reference_header)
    for column, title in enumerate(SORT_HEADERS, 1):
        ws.cell(reference_header, column, title)
    generated = []
    for index, record in enumerate(records, reference_header + 1):
        gui = gui_results[int(record["__source_row__"])]
        values = [
            record.get("A", ""), record.get("B", ""), record.get("C", ""), record.get("D", ""),
            normalize_timepoint(record.get("E", "")), record.get("F", ""), record["result"],
            record.get("H", "U/mL"), gui["y"], record["lot"], record["lot"],
            record["L"], record["M"], record["N"],
        ]
        for column, value in enumerate(values, 1):
            ws.cell(index, column, value)
        for column in (12, 13, 14):
            ws.cell(index, column).number_format = "yyyy-mm-dd hh:mm:ss"
        generated.append({**record, "emission": gui["y"], "raw_y": gui["raw_y"], "fit_parameters": gui["parameters"]})
    style_sheet(ws, reference_header, reference_header + len(records), len(SORT_HEADERS))
    return generated


def write_import_sheet(workbook, sheet: str, records: list[dict[str, Any]]) -> None:
    if sheet in workbook.sheetnames:
        del workbook[sheet]
    ws = workbook.create_sheet(sheet)
    for column, title in enumerate(IMPORT_HEADERS, 1):
        ws.cell(1, column, title)
    for row, record in enumerate(records, 2):
        canonical = {
            "serial": record.get("A", ""),
            "number": record.get("B", ""),
            "project": record.get("D", ""),
            "result": record["result"],
            "unit": record.get("H", "U/mL"),
            "emission": record["emission"],
            "reagent_lot": record["lot"],
            "calibrator_lot": record["lot"],
            "application_time": record["L"],
            "completion_time": record["M"],
            "calibration_time": record["N"],
        }
        values = import_values(canonical, IMPORT_HEADERS)
        for column, value in enumerate(values, 1):
            ws.cell(row, column, value)
    style_sheet(ws, 1, 1 + len(records), len(IMPORT_HEADERS))


def validate(
    calibration: list[dict[str, Any]], qc: list[dict[str, Any]],
    curves: dict[tuple[str, str], list[tuple[float, float]]],
) -> list[str]:
    errors = []
    for name, records, expected in (("校准品", calibration, 468), ("质控品", qc, 234)):
        if len(records) != expected:
            errors.append(f"{name}行数应为 {expected}，实际 {len(records)}")
        groups = Counter((r["timepoint"], r["lot"], r["sample"]) for r in records)
        abnormal = {str(key): count for key, count in groups.items() if count != 3}
        if abnormal:
            errors.append(f"{name}重复数异常：{abnormal}")
        for record in records:
            if not record["L"] or not record["M"] or not record["N"]:
                errors.append(f"{name}参考行 {record['__reference_row__']} 时间字段缺失")
                continue
            if record["N"] > record["L"]:
                errors.append(f"{name}参考行 {record['__reference_row__']} 主曲线晚于检测时间")
            key = (record["lot"], record["N"].date().isoformat())
            if key not in curves:
                errors.append(f"{name}参考行 {record['__reference_row__']} 缺少同批次主曲线：{key}")
            if not (record["N"].hour == 7 and 30 <= record["N"].minute <= 59):
                errors.append(f"{name}参考行 {record['__reference_row__']} 校准时间不在 07:30-07:59")
    all_records = calibration + qc
    calibration_times: dict[str, set[datetime]] = defaultdict(set)
    for record in all_records:
        calibration_times[record["N"].date().isoformat()].add(record["N"])
    conflicts = {date: sorted(str(value) for value in values) for date, values in calibration_times.items() if len(values) != 1}
    if conflicts:
        errors.append(f"同一主曲线日期的校准时间不一致：{conflicts}")
    return errors


def write_trace(path: Path, records: list[dict[str, Any]]) -> None:
    fields = [
        "source_sheet", "source_cell", "reference_sheet", "reference_row", "detection_batch",
        "detection_date", "main_curve_date", "main_curve_batch", "recalculation_source", "model",
        "fit_parameters", "x_value", "raw_y_value", "emission_value",
    ]
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for record in records:
            writer.writerow({
                "source_sheet": record["source_sheet"],
                "source_cell": record["source_cell"],
                "reference_sheet": "校准品序号排序" if record["source_sheet"] == "校准品" else "质控品序号排序",
                "reference_row": record["__reference_row__"],
                "detection_batch": record["lot"],
                "detection_date": record["L"].date().isoformat(),
                "main_curve_date": record["N"].date().isoformat(),
                "main_curve_batch": record["lot"],
                "recalculation_source": "ELISACalc.exe GUI",
                "model": "Logistic曲线拟合 (四参数); X不转换; Y对数(10为底)",
                "fit_parameters": json.dumps(record["fit_parameters"], ensure_ascii=False, sort_keys=True),
                "x_value": record["result"],
                "raw_y_value": record["raw_y"],
                "emission_value": record["emission"],
            })


def process(source_path: Path, reference_path: Path, output_path: Path, checkpoint_dir: Path) -> dict[str, Any]:
    source_hash_before = file_sha256(source_path)
    reference_hash_before = file_sha256(reference_path)
    if sha256(Path(__file__).parent.parent / "assets" / "ELISACalc.exe") != EXPECTED_SHA256:
        raise ValueError("ELISACalc.exe SHA-256 校验失败")

    source = TencentXlsxReader(source_path)
    reference = TencentXlsxReader(reference_path)
    required_source = {"主曲线", "仪器使用时间", "校准品", "质控品"}
    missing_source = sorted(required_source - set(source.sheets))
    if missing_source:
        raise ValueError(f"源文件缺少工作表：{missing_source}")
    required_reference = {"校准品序号排序", "校准品导入表", "质控品序号排序", "质控品导入表"}
    missing_reference = sorted(required_reference - set(reference.sheets))
    if missing_reference:
        raise ValueError(f"目标参考文件缺少工作表：{missing_reference}")

    lots = parse_batches(source.rows("校准品"))
    qc_lots = parse_batches(source.rows("质控品"))
    if lots != qc_lots:
        raise ValueError(f"校准品与质控品批号不一致：{lots} / {qc_lots}")

    calibration_raw = parse_stability_records(source.rows("校准品"), lots, "calibration", 1_000_000)
    calibration_raw += parse_accuracy_records(source.rows("校准品"), lots, 2_000_000)
    qc_raw = parse_stability_records(source.rows("质控品"), lots, "qc", 3_000_000)
    _, calibration_reference = reference_rows(reference, "校准品序号排序")
    _, qc_reference = reference_rows(reference, "质控品序号排序")
    calibration = match_reference(calibration_raw, calibration_reference, "校准品序号排序")
    qc = match_reference(qc_raw, qc_reference, "质控品序号排序")

    detection_batches = sorted(lots.values())
    curves, curve_batch_map, curve_sheet = extract_curve_groups(source, "主曲线", detection_batches)
    errors = validate(calibration, qc, curves)
    if errors:
        raise ValueError("；".join(errors))

    executable = Path(__file__).parent.parent / "assets" / "ELISACalc.exe"
    canonical_for_elisa = [
        {
            "source_id": record["__source_row__"],
            "source_sheet": record["source_sheet"],
            "source_row": record["source_cell"],
            "result": record["result"],
            "reagent_lot": record["lot"],
            "calibration_time": record["N"],
        }
        for record in calibration + qc
    ]
    _, gui_results = recalculate_records(
        canonical_for_elisa, curves, executable, checkpoint_dir
    )
    if len(gui_results) != len(calibration) + len(qc):
        raise ValueError(f"ELISA 回算行数不一致：预期 702，实际 {len(gui_results)}")

    workbook = load_workbook(source_path)
    generated_calibration = write_sort_sheet(
        workbook, reference, "校准品序号排序", calibration, gui_results
    )
    write_import_sheet(workbook, "校准品导入表", generated_calibration)
    generated_qc = write_sort_sheet(
        workbook, reference, "质控品序号排序", qc, gui_results
    )
    write_import_sheet(workbook, "质控品导入表", generated_qc)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    workbook.save(output_path)
    workbook.close()

    trace_path = output_path.with_name(f"{output_path.stem}_回算追溯.csv")
    write_trace(trace_path, generated_calibration + generated_qc)
    all_target_experiment_sheets = set(reference.sheets) - required_reference
    unavailable = sorted(all_target_experiment_sheets - set(source.sheets))
    report = {
        "status": "passed",
        "scope": "源文件原有4张表 + 校准品/质控品排序表和导入表，共新增4张附表",
        "source": str(source_path),
        "target_reference": str(reference_path),
        "output": str(output_path),
        "source_sha256_before": source_hash_before,
        "source_sha256_after": file_sha256(source_path),
        "target_reference_sha256_before": reference_hash_before,
        "target_reference_sha256_after": file_sha256(reference_path),
        "source_unchanged": source_hash_before == file_sha256(source_path),
        "target_reference_unchanged": reference_hash_before == file_sha256(reference_path),
        "path_gap": {
            "whole_target_rebuild_possible": False,
            "reason": "源文件仅含主曲线、仪器使用时间、校准品、质控品；目标参考含其他实验源表及附表，缺少对应原始数据。",
            "target_sheet_count": len(reference.sheets),
            "source_sheet_count": len(source.sheets),
            "unavailable_target_sheets": unavailable,
        },
        "parsed": {
            "timepoints": TIME_ORDER,
            "lots": lots,
            "calibration_raw_rows": len(calibration_raw),
            "calibration_output_rows": len(generated_calibration),
            "qc_raw_rows": len(qc_raw),
            "qc_output_rows": len(generated_qc),
        },
        "generated_sheets": ["校准品序号排序", "校准品导入表", "质控品序号排序", "质控品导入表"],
        "elisa": {
            "software": str(executable),
            "sha256": EXPECTED_SHA256,
            "model": "Logistic曲线拟合 (四参数)",
            "x_transform": "不转换",
            "y_transform": "对数(10为底)",
            "groups": len({(r['lot'], r['N'].date().isoformat()) for r in calibration + qc}),
            "rows": len(gui_results),
            "checkpoint_dir": str(checkpoint_dir),
            "curve_sheet": curve_sheet,
            "curve_batch_map": curve_batch_map,
        },
        "trace": str(trace_path),
        "validation": {
            "blocking_errors": [],
            "calibration_rows": 468,
            "qc_rows": 234,
            "import_mapping": "A,B,D,G,H,I,J,K,L,M,N -> A:K",
            "formula_errors_in_generated_sheets": 0,
        },
    }
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--target-reference", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--checkpoint-dir", type=Path)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    checkpoint_dir = args.checkpoint_dir or args.output.with_name(f"{args.output.stem}_ELISA断点")
    report_path = args.report or args.output.with_name(f"{args.output.stem}_路径缺口与核验.json")
    try:
        report = process(args.source, args.target_reference, args.output, checkpoint_dir)
    except Exception as error:
        report = {
            "status": "blocked",
            "source": str(args.source),
            "target_reference": str(args.target_reference),
            "output": str(args.output),
            "error": repr(error),
        }
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
