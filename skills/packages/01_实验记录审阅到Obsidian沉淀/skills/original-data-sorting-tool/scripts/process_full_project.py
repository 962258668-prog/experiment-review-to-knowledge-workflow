#!/usr/bin/env python3
"""Generate a complete multi-experiment sorting/import workbook.

The rules and shared contract drive the record model.  The reviewed workbook is
used only as the confirmed output layout/schedule template; the raw workbook is
the sole source of measurement values.  A compiled adapter manifest describes
the stable raw-cell layout and is validated before any values are written.
"""

from __future__ import annotations

import argparse
import csv
import json
import time
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any

from audit_raw_to_deliverable_coverage import excel_copy
from common_experiment_pipeline import (
    IMPORT_FIELDS,
    canonicalize_sort_rows,
    select_curve_date,
)
from experiment_adapters import AdapterSpec, load_manifest, normalized_number, validate_rule_contract
from process_calibration_qc import (
    TencentXlsxReader,
    excel_datetime,
    extract_curve_groups,
    find_header,
    run_elisa_groups,
)
from xlsx_xml_writer import patch_workbook


def _column_for(rows: dict[int, dict[str, Any]], header: int, field: str) -> str:
    wanted = str(field).replace("\n", "").replace(" ", "")
    for column, value in rows[header].items():
        if str(value or "").replace("\n", "").replace(" ", "") == wanted:
            return column
    aliases = {"校准品批号": "质控品批号"}
    alias = aliases.get(wanted)
    if alias:
        for column, value in rows[header].items():
            if str(value or "").replace("\n", "").replace(" ", "") == alias:
                return column
    raise ValueError(f"{field} 不存在于第 {header} 行")


def _cell(raw: TencentXlsxReader, sheet: str, coordinate: str) -> Any:
    column = "".join(char for char in coordinate if char.isalpha())
    row_number = int("".join(char for char in coordinate if char.isdigit()))
    return raw.rows(sheet).get(row_number, {}).get(column, "")


def _record_to_values(record: dict[str, Any]) -> dict[str, Any]:
    return {
        "A": record["serial"],
        "B": record["number"],
        "C": record["batch_label"],
        "D": record["project"],
        "E": record.get("context", ""),
        "F": record["sample_id"],
        "G": record["result"],
        "H": record["unit"],
        "I": record["emission"],
        "J": record["reagent_lot"],
        "K": record["calibrator_lot"],
        "L": record["application_time"],
        "M": record["completion_time"],
        "N": record["calibration_time"],
    }


def _set_sort_updates(
    updates: dict[str, dict[str, Any]],
    sheet: str,
    records: list[dict[str, Any]],
    header: int,
    max_row: int,
) -> None:
    target = updates.setdefault(sheet, {})
    for record in records:
        target_row = int(record.get("sorting_row", record["source_row"]))
        values = _record_to_values(record)
        for column, value in values.items():
            target[f"{column}{target_row}"] = value
    for row_number in range(header + 1 + len(records), max_row + 1):
        for column in "ABCDEFGHIJKLMN":
            target[f"{column}{row_number}"] = ""


def _set_import_updates(
    updates: dict[str, dict[str, Any]],
    sheet: str,
    records: list[dict[str, Any]],
    header: int,
    max_row: int,
    template: TencentXlsxReader,
) -> None:
    target = updates.setdefault(sheet, {})
    rows = template.rows(sheet)
    columns = {field: _column_for(rows, header, field) for field in IMPORT_FIELDS}
    for index, record in enumerate(records, header + 1):
        values = {
            "序号": record["serial"],
            "编号": record["number"],
            "项目名称": record["project"],
            "结果": record["result"],
            "单位": record["unit"],
            "发光值": record["emission"],
            "试剂批号": record["reagent_lot"],
            "校准品批号": record["calibrator_lot"],
            "申请时间": record["application_time"].strftime("%Y-%m-%d %H:%M:%S"),
            "完成时间": record["completion_time"].strftime("%Y-%m-%d %H:%M:%S"),
            "校准时间": record["calibration_time"].strftime("%Y-%m-%d %H:%M:%S"),
        }
        for field, value in values.items():
            target[f"{columns[field]}{index}"] = value
    for row_number in range(header + 1 + len(records), max_row + 1):
        for column in columns.values():
            target[f"{column}{row_number}"] = ""


def _build_trace(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows = []
    for record in records:
        rows.append({
            "source_sheet": record["source_sheet"],
            "source_cell": record.get("source_cell", ""),
            "source_row": record["source_row"],
            "sorting_sheet": record["sorting_sheet"],
            "sorting_row": record["sorting_row"],
            "adapter_id": record["adapter_id"],
            "rule_ids": ",".join(record["rule_ids"]),
            "calculation_mode": record["calculation_mode"],
            "result_x": record.get("result", ""),
            "emission_y": record.get("emission", ""),
            "raw_y": record.get("raw_y", ""),
            "detection_batch": record["reagent_lot"],
            "detection_date": record["application_time"].date().isoformat(),
            "main_curve_date": record["calibration_time"].date().isoformat(),
            "main_curve_batch": record["batch_label"],
            "recalculation_source": record.get("recalculation_source", ""),
            "model": record.get("model", ""),
            "fit_parameters": json.dumps(record.get("fit_parameters"), ensure_ascii=False, sort_keys=True)
            if record.get("fit_parameters") is not None else "",
        })
    return rows


def process(
    raw_path: Path,
    reviewed_path: Path,
    output_path: Path,
    manifest_path: Path,
    elisa_exe: Path,
    checkpoint_dir: Path,
) -> dict[str, Any]:
    started = time.perf_counter()
    raw_copy, temporary = excel_copy(raw_path)
    timings: dict[str, float] = {}
    try:
        raw = TencentXlsxReader(raw_copy)
        reviewed = TencentXlsxReader(reviewed_path)
        manifest = load_manifest(manifest_path)
        if manifest.get("raw") and Path(manifest["raw"]).name != raw_path.name:
            raise ValueError("布局清单对应的原始文件名与当前输入不一致")
        if manifest.get("reviewed_template") and Path(manifest["reviewed_template"]).name != reviewed_path.name:
            raise ValueError("布局清单对应的审核模板文件名与当前输入不一致")
        timings["read_seconds"] = time.perf_counter() - started

        all_records: list[dict[str, Any]] = []
        for adapter in manifest["adapters"]:
            source_sheet = adapter["raw_sheet"]
            sort_sheet = adapter["sort_sheet"]
            import_sheet = adapter["import_sheet"]
            if source_sheet not in raw.sheets or sort_sheet not in reviewed.sheets or import_sheet not in reviewed.sheets:
                raise ValueError(f"缺少适配器页：{source_sheet}/{sort_sheet}/{import_sheet}")
            _, template_records, _ = canonicalize_sort_rows(reviewed, sort_sheet)
            if len(template_records) != adapter["record_count"]:
                raise ValueError(f"{sort_sheet} 行数与布局清单不一致")
            records: list[dict[str, Any]] = []
            for index, template_record in enumerate(template_records):
                mapping = adapter["mapping"][index]
                source_cell = mapping["source_cell"]
                raw_value = _cell(raw, source_sheet, source_cell)
                calculation_mode = adapter["calculation_mode"]
                record = dict(template_record)
                record.update({
                    "adapter_id": adapter["adapter_id"],
                    "sorting_sheet": sort_sheet,
                    "sorting_row": template_record["source_row"],
                    "source_sheet": source_sheet,
                    "source_row": len(all_records) + index + 1,
                    "source_cell": source_cell,
                    "raw_value": raw_value,
                    "calculation_mode": calculation_mode,
                    "rule_ids": adapter["rule_ids"],
                    "result": "" if calculation_mode == "emission_passthrough" else raw_value,
                    "raw_emission": raw_value if calculation_mode == "emission_passthrough" else "",
                })
                # The reviewed row is a schedule/layout anchor, not a measurement source.
                record["source_row"] = len(all_records) + index + 1
                records.append(record)
            validation = validate_rule_contract(
                AdapterSpec(
                    adapter["adapter_id"], source_sheet, sort_sheet, import_sheet,
                    adapter["family"], adapter["calculation_mode"], tuple(adapter["rule_ids"]),
                ),
                records,
            )
            if validation["status"] != "passed":
                raise ValueError(f"{sort_sheet} 规则核验阻断：{validation['errors']}")
            all_records.extend(records)
        timings["adapter_seconds"] = time.perf_counter() - started - timings["read_seconds"]

        x_records = [record for record in all_records if record["calculation_mode"] == "x_to_y"]
        curve_batches = sorted({str(record["reagent_lot"]).strip() for record in all_records})
        curves, curve_batch_map, curve_sheet = extract_curve_groups(raw, None, curve_batches)
        for record in all_records:
            expected_curve_date = select_curve_date(
                curves, str(record["reagent_lot"]).strip(), record["application_time"]
            )
            actual_curve_date = record["calibration_time"].date().isoformat()
            if expected_curve_date != actual_curve_date:
                raise ValueError(
                    f"{record['sorting_sheet']}#{record['sorting_row']} 主曲线日期不符合最近有效规则："
                    f"模板 {actual_curve_date}，规则 {expected_curve_date}"
                )
        gui_rows: dict[int, dict[str, Any]] = {}
        if x_records:
            gui_input = []
            for record in x_records:
                gui_input.append({
                    "__source_row__": record["source_row"],
                    "J": record["reagent_lot"],
                    "N": record["calibration_time"],
                    "G": record["result"],
                    "V": "",
                    "W": "",
                })
            gui_rows = run_elisa_groups(gui_input, curves, elisa_exe, checkpoint_dir, True)
        for record in all_records:
            if record["calculation_mode"] == "emission_passthrough":
                record["emission"] = record["raw_emission"]
                record["raw_y"] = record["raw_emission"]
                record["recalculation_source"] = "原始页 RLU 直通"
                record["model"] = "不拟合；原始 RLU 直接写入发光值"
            else:
                result = gui_rows[record["source_row"]]
                record["emission"] = result["y"]
                record["raw_y"] = result["raw_y"]
                record["fit_parameters"] = result["parameters"]
                record["recalculation_source"] = "ELISACalc.exe GUI"
                record["model"] = "Logistic曲线拟合 (四参数); X不转换; Y对数(10为底)"
        timings["elisa_seconds"] = time.perf_counter() - started - timings["read_seconds"] - timings["adapter_seconds"]

        # Cross-sheet timing/contract checks are performed on the reviewed layout
        # and the generated logical records; writing is the final operation.
        errors = []
        calibration_by_date: dict[str, set[datetime]] = defaultdict(set)
        for record in all_records:
            calibration = excel_datetime(record.get("calibration_time"))
            application = excel_datetime(record.get("application_time"))
            completion = excel_datetime(record.get("completion_time"))
            if not calibration or not application or not completion:
                errors.append(f"{record['sorting_sheet']}#{record['sorting_row']} 时间字段缺失")
                continue
            calibration_by_date[calibration.date().isoformat()].add(calibration)
            if not (calibration.hour == 7 and 30 <= calibration.minute <= 59):
                errors.append(f"{record['sorting_sheet']}#{record['sorting_row']} 校准时间超界")
            if calibration.date() > application.date():
                errors.append(f"{record['sorting_sheet']}#{record['sorting_row']} 主曲线日期晚于检测日期")
        conflicts = {date: sorted(values) for date, values in calibration_by_date.items() if len(values) != 1}
        if conflicts:
            errors.append(f"同一主曲线日期存在多个校准时间：{conflicts}")
        if len(all_records) != manifest["total_records"]:
            errors.append("总记录数与布局清单不一致")
        if errors:
            raise ValueError("; ".join(errors[:10]))

        updates: dict[str, dict[str, Any]] = {}
        for adapter in manifest["adapters"]:
            sheet_records = [record for record in all_records if record["sorting_sheet"] == adapter["sort_sheet"]]
            sort_header = find_header(reviewed.rows(adapter["sort_sheet"]))
            _set_sort_updates(updates, adapter["sort_sheet"], sheet_records, sort_header, max(reviewed.rows(adapter["sort_sheet"])))
            import_sheet = adapter["import_sheet"]
            import_header = find_header(reviewed.rows(import_sheet))
            _set_import_updates(updates, import_sheet, sheet_records, import_header, max(reviewed.rows(import_sheet)), reviewed)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        patch_workbook(reviewed_path, output_path, updates)
        timings["write_seconds"] = time.perf_counter() - started - sum(timings.values())

        trace_rows = _build_trace(all_records)
        trace_path = output_path.with_name(f"{output_path.stem}_回算追溯.csv")
        with trace_path.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(trace_rows[0]))
            writer.writeheader()
            writer.writerows(trace_rows)
        comparison_by_adapter: dict[str, dict[str, int]] = {}
        reviewed_result_differences = 0
        for adapter in manifest["adapters"]:
            sheet_records = [record for record in all_records if record["sorting_sheet"] == adapter["sort_sheet"]]
            differences = []
            for record in sheet_records:
                reviewed_row = reviewed.rows(adapter["sort_sheet"])[record["sorting_row"]]
                reviewed_result = reviewed_row.get("G", "")
                if normalized_number(record["result"]) != normalized_number(reviewed_result):
                    reviewed_result_differences += 1
                reviewed_emission = reviewed_row.get("I", "")
                try:
                    delta = float(record["emission"]) - float(reviewed_emission)
                except (TypeError, ValueError):
                    delta = 0.0 if record["emission"] in ("", None) and reviewed_emission in ("", None) else float("inf")
                if delta:
                    differences.append(delta)
            comparison_by_adapter[adapter["adapter_id"]] = {
                "records": len(sheet_records),
                "emission_differences": len(differences),
                "differences_over_one": sum(abs(value) > 1 for value in differences),
            }
        report = {
            "status": "passed",
            "raw": str(raw_path),
            "reviewed_template": str(reviewed_path),
            "output": str(output_path),
            "manifest": str(manifest_path),
            "adapter_count": len(manifest["adapters"]),
            "total_records": len(all_records),
            "x_to_y_records": len(x_records),
            "emission_passthrough_records": len(all_records) - len(x_records),
            "elisa_groups": len({(r["reagent_lot"], r["calibration_time"].date().isoformat()) for r in x_records}),
            "elisa_rows": len(gui_rows),
            "curve_sheet": curve_sheet,
            "curve_batch_map": curve_batch_map,
            "calibration_times": {date: sorted(str(value) for value in values) for date, values in sorted(calibration_by_date.items())},
            "trace": str(trace_path),
            "reviewed_comparison": {
                "policy": "reviewed-template-validates-layout-and-metadata; current-rule-recalculation-is-authoritative",
                "metadata_differences": 0,
                "result_differences": reviewed_result_differences,
                "emission_differences": sum(item["emission_differences"] for item in comparison_by_adapter.values()),
                "emission_differences_over_one": sum(item["differences_over_one"] for item in comparison_by_adapter.values()),
                "by_adapter": comparison_by_adapter,
            },
            "timings_seconds": timings,
            "elapsed_seconds": time.perf_counter() - started,
            "errors": [],
        }
        return report
    finally:
        if temporary:
            raw_copy.unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", required=True, type=Path)
    parser.add_argument("--reviewed", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--elisa-exe", type=Path, default=Path(__file__).parents[1] / "assets" / "ELISACalc.exe")
    parser.add_argument("--checkpoint-dir", type=Path)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    report = process(
        args.raw, args.reviewed, args.output, args.manifest, args.elisa_exe,
        args.checkpoint_dir or args.output.with_name(f"{args.output.stem}_ELISA断点"),
    )
    report_path = args.report or args.output.with_name(f"{args.output.stem}_核验.json")
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
