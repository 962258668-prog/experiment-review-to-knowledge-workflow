#!/usr/bin/env python3
"""Audit whether raw experiment pages cover reviewed sorting-table measurements."""

from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import tempfile
import zipfile
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

from common_experiment_pipeline import canonicalize_sort_rows
from process_calibration_qc import TencentXlsxReader


EXPERIMENT_SPECS = [
    ("参考区间", "参考区间排序", "simple_sample_table", "x_to_y"),
    ("校准曲线效期", "校准曲线效期排序", "multi_day_batch_matrix", "x_to_y"),
    ("可报告区间", "可报告区间排序", "dilution_series", "x_to_y"),
    ("线性区间", "线性区间排序", "dilution_series", "x_to_y"),
    ("高剂量", "高剂量钩状效应排序", "high_dose_rlu", "emission_passthrough"),
    ("分析特异性", "分析特异性排序", "interference_matrix", "x_to_y"),
    ("定量限", "定量限排序", "repeat_measurement_matrix", "x_to_y"),
    ("检出限", "检出限排序", "repeat_measurement_matrix", "x_to_y"),
    ("空白限", "空白限排序", "repeat_measurement_matrix", "x_to_y"),
    ("正确度", "正确度排序", "reference_material_matrix", "x_to_y"),
    ("精密度", "精密度排序", "multi_day_batch_matrix", "x_to_y"),
    ("校准品", "校准品序号排序", "calibration_qc_composite", "x_to_y"),
    ("质控品", "质控品序号排序", "calibration_qc_composite", "x_to_y"),
    ("抗凝剂", "抗凝剂排序", "paired_sample_table", "x_to_y"),
    ("适用样本类型", "适用样本类型排序", "paired_sample_table", "x_to_y"),
    ("样本稳定性", "样本稳定性排序", "stability_timepoint_matrix", "x_to_y"),
]


def is_xlsx(path: Path) -> bool:
    return zipfile.is_zipfile(path)


def excel_copy(path: Path) -> tuple[Path, bool]:
    if is_xlsx(path):
        return path, False
    target_fd, target_name = tempfile.mkstemp(prefix="raw-coverage-", suffix=".xlsx")
    os.close(target_fd)
    target = Path(target_name)
    target.unlink(missing_ok=True)
    script_fd, script_name = tempfile.mkstemp(prefix="raw-coverage-", suffix=".ps1")
    os.close(script_fd)
    script_path = Path(script_name)
    script_path.write_text(
        """param([string]$Source, [string]$Target)
$excel = $null
$workbook = $null
try {
    $excel = New-Object -ComObject Excel.Application
    $excel.Visible = $false
    $excel.DisplayAlerts = $false
    $workbook = $excel.Workbooks.Open($Source, 0, $true)
    $workbook.SaveAs($Target, 51)
} finally {
    if ($null -ne $workbook) { $workbook.Close($false) }
    if ($null -ne $excel) { $excel.Quit() }
}
""",
        encoding="utf-8-sig",
    )
    try:
        completed = subprocess.run(
            [
                "powershell.exe", "-NoProfile", "-NonInteractive",
                "-ExecutionPolicy", "Bypass", "-File", str(script_path),
                "-Source", str(path), "-Target", str(target),
            ],
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        if completed.returncode != 0 or not target.exists():
            raise RuntimeError(
                "Excel COM 只读转换失败："
                + (completed.stderr.strip() or completed.stdout.strip() or "未生成临时 XLSX")
            )
    finally:
        script_path.unlink(missing_ok=True)
    return target, True


def normalized_scalar(value: Any) -> tuple[str, str] | None:
    if value is None or value == "" or isinstance(value, (datetime, bool)):
        return None
    if isinstance(value, (int, float)):
        number = float(value)
    else:
        text = str(value).strip()
        try:
            number = float(text)
        except ValueError:
            return None
    if not math.isfinite(number):
        return None
    return "number", format(number, ".12g")


def numeric_counter(rows: dict[int, dict[str, Any]]) -> Counter[tuple[str, str]]:
    counter: Counter[tuple[str, str]] = Counter()
    for row in rows.values():
        for value in row.values():
            normalized = normalized_scalar(value)
            if normalized:
                counter[normalized] += 1
    return counter


def multiset_coverage(
    values: list[Any], source: Counter[tuple[str, str]]
) -> dict[str, Any]:
    required: Counter[tuple[str, str]] = Counter()
    invalid = 0
    for value in values:
        normalized = normalized_scalar(value)
        if normalized is None:
            invalid += 1
        else:
            required[normalized] += 1
    missing = required - source
    covered = sum(required.values()) - sum(missing.values())
    return {
        "delivery_nonempty_numeric_rows": sum(required.values()),
        "delivery_non_numeric_rows": invalid,
        "covered_with_multiplicity": covered,
        "missing_with_multiplicity": sum(missing.values()),
        "coverage_rate": covered / sum(required.values()) if required else 1.0,
        "missing_examples": [
            {"value": value, "count": count}
            for (_, value), count in missing.most_common(20)
        ],
    }


def comparable(value: Any) -> str:
    if value is None:
        return ""
    normalized = normalized_scalar(value)
    if normalized:
        return normalized[1]
    return str(value).strip()


def cell_differences(
    left: dict[int, dict[str, Any]], right: dict[int, dict[str, Any]]
) -> dict[str, Any]:
    differences = []
    cells = {
        (row_number, column)
        for rows in (left, right)
        for row_number, row in rows.items()
        for column in row
    }
    for row_number, column in sorted(cells):
        left_value = comparable(left.get(row_number, {}).get(column, ""))
        right_value = comparable(right.get(row_number, {}).get(column, ""))
        if left_value != right_value:
            differences.append({
                "cell": f"{column}{row_number}",
                "raw": left_value,
                "reviewed": right_value,
            })
    return {"difference_count": len(differences), "examples": differences[:20]}


def find_sheet(reader: TencentXlsxReader, expected: str) -> str | None:
    if expected in reader.sheets:
        return expected
    normalized = expected.replace(" ", "")
    matches = [name for name in reader.sheets if name.replace(" ", "") == normalized]
    return matches[0] if len(matches) == 1 else None


def audit(raw: TencentXlsxReader, reviewed: TencentXlsxReader) -> dict[str, Any]:
    source_page_comparisons = []
    for raw_sheet in raw.sheets:
        reviewed_sheet = find_sheet(reviewed, raw_sheet)
        comparison = (
            cell_differences(raw.rows(raw_sheet), reviewed.rows(reviewed_sheet))
            if reviewed_sheet else {
                "difference_count": None,
                "examples": [],
                "note": "最终总表无同名原始页",
            }
        )
        source_page_comparisons.append({
            "raw_sheet": raw_sheet,
            "reviewed_sheet": reviewed_sheet,
            **comparison,
        })
    experiments = []
    for raw_name, sort_name, adapter_family, calculation_mode in EXPERIMENT_SPECS:
        actual_raw = find_sheet(raw, raw_name)
        actual_sort = find_sheet(reviewed, sort_name)
        if not actual_raw or not actual_sort:
            experiments.append({
                "raw_sheet": raw_name,
                "sort_sheet": sort_name,
                "status": "blocked",
                "errors": [
                    *( [] if actual_raw else ["处理前文件缺少原始页"] ),
                    *( [] if actual_sort else ["最终总表缺少排序页"] ),
                ],
            })
            continue
        _, records, _ = canonicalize_sort_rows(reviewed, actual_sort)
        source_values = numeric_counter(raw.rows(actual_raw))
        if calculation_mode == "emission_passthrough":
            values = [record.get("emission") for record in records]
            blank_results = sum(1 for record in records if record.get("result") in (None, ""))
            output_field = "emission"
        else:
            values = [record.get("result") for record in records]
            blank_results = sum(1 for value in values if value in (None, ""))
            output_field = "result"
        coverage = multiset_coverage(values, source_values)
        same_page = find_sheet(reviewed, raw_name)
        source_page_comparison = (
            cell_differences(raw.rows(actual_raw), reviewed.rows(same_page))
            if same_page else {"difference_count": None, "examples": [], "note": "最终总表无同名原始页"}
        )
        errors = []
        if coverage["missing_with_multiplicity"]:
            errors.append("排序表测量值不能由原始页数值多重集完全覆盖")
        if calculation_mode == "emission_passthrough" and blank_results != len(records):
            errors.append("RLU 直通实验的结果列并非全空")
        if calculation_mode == "x_to_y" and blank_results:
            errors.append("X→Y 实验存在空结果")
        experiments.append({
            "raw_sheet": actual_raw,
            "sort_sheet": actual_sort,
            "adapter_family": adapter_family,
            "calculation_mode": calculation_mode,
            "sort_rows": len(records),
            "audited_output_field": output_field,
            "blank_result_rows": blank_results,
            "coverage": coverage,
            "source_page_comparison": source_page_comparison,
            "status": "blocked" if errors else "passed",
            "errors": errors,
        })
    return {
        "status": "blocked" if any(item["status"] != "passed" for item in experiments) else "passed",
        "raw_sheet_count": len(raw.sheets),
        "reviewed_sheet_count": len(reviewed.sheets),
        "experiment_count": len(experiments),
        "adapter_families": sorted({
            item["adapter_family"] for item in experiments if "adapter_family" in item
        }),
        "source_page_comparisons": source_page_comparisons,
        "changed_source_pages": [
            item for item in source_page_comparisons if item["difference_count"] not in (0, None)
        ],
        "experiments": experiments,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", required=True, type=Path)
    parser.add_argument("--reviewed", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    raw_copy, temporary = excel_copy(args.raw)
    try:
        report = {
            "raw": str(args.raw),
            "reviewed": str(args.reviewed),
            "audit": audit(TencentXlsxReader(raw_copy), TencentXlsxReader(args.reviewed)),
        }
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if report["audit"]["status"] == "passed" else 1
    finally:
        if temporary:
            raw_copy.unlink(missing_ok=True)


if __name__ == "__main__":
    raise SystemExit(main())
