#!/usr/bin/env python3
"""Generate reviewed calibration/QC sorting and import sheets from a Tencent XLSX export.

The source workbook may contain Tencent-exported style XML that openpyxl cannot parse.
This script therefore reads source cell values directly from XLSX XML and uses a valid
review workbook only as the formatting/output template.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import zipfile
from collections import defaultdict
from datetime import datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

from openpyxl import load_workbook

from elisa_gui_adapter import EXPECTED_SHA256, ElisaGui, sha256


MAIN_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
NS = {"a": MAIN_NS}
EXCEL_EPOCH = datetime(1899, 12, 30)
CELL_RE = re.compile(r"([A-Z]+)(\d+)$")


def round_emission(value: float | str) -> int:
    """Round an ELISACalc decimal Y using the laboratory's 5-up convention."""
    return int(Decimal(str(value)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def col_index(col: str) -> int:
    result = 0
    for char in col:
        result = result * 26 + ord(char) - 64
    return result


def col_name(index: int) -> str:
    result = ""
    while index:
        index, rem = divmod(index - 1, 26)
        result = chr(65 + rem) + result
    return result


def excel_datetime(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        return value
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return EXCEL_EPOCH + timedelta(days=float(value))
    text = str(value).strip().strip("'")
    for fmt in (
        "%Y-%m-%d %H:%M:%S",
        "%Y/%m/%d %H:%M:%S",
        "%Y/%m/%d %H:%M",
        "%Y/%m/%d %H:%M:%S.%f",
        "%Y-%m-%d %H:%M:%S.%f",
    ):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            pass
    try:
        return EXCEL_EPOCH + timedelta(days=float(text))
    except ValueError:
        return None


def scalar(value: Any) -> Any:
    if value is None or value == "":
        return ""
    if isinstance(value, (int, float, datetime)):
        return value
    text = str(value).strip().strip("'")
    if re.fullmatch(r"-?\d+", text):
        return int(text)
    if re.fullmatch(r"-?(?:\d+\.\d*|\d*\.\d+)", text):
        return float(text)
    return text


class TencentXlsxReader:
    """Read worksheet values from XLSX XML without parsing the workbook stylesheet."""

    def __init__(self, path: Path):
        self.path = path
        self.sheets: dict[str, dict[int, dict[str, Any]]] = {}
        self._read()

    def _read(self) -> None:
        with zipfile.ZipFile(self.path) as archive:
            workbook = ET.fromstring(archive.read("xl/workbook.xml"))
            rels = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
            targets = {node.attrib["Id"]: node.attrib["Target"] for node in rels}
            shared: list[str] = []
            if "xl/sharedStrings.xml" in archive.namelist():
                root = ET.fromstring(archive.read("xl/sharedStrings.xml"))
                shared = [
                    "".join(node.text or "" for node in item.findall(".//a:t", NS))
                    for item in root.findall("a:si", NS)
                ]
            for sheet in workbook.find("a:sheets", NS):
                name = sheet.attrib["name"]
                target = targets[sheet.attrib[f"{{{REL_NS}}}id"]].replace("\\", "/")
                if target.startswith("/"):
                    target = target.lstrip("/")
                sheet_path = target if target.startswith("xl/") else f"xl/{target}"
                root = ET.fromstring(archive.read(sheet_path))
                rows: dict[int, dict[str, Any]] = {}
                for row in root.findall(".//a:sheetData/a:row", NS):
                    row_values: dict[str, Any] = {}
                    for cell in row.findall("a:c", NS):
                        ref = cell.attrib["r"]
                        match = CELL_RE.match(ref)
                        if not match:
                            continue
                        column = match.group(1)
                        inline = cell.find("a:is", NS)
                        value_node = cell.find("a:v", NS)
                        if inline is not None:
                            value: Any = "".join(
                                node.text or "" for node in inline.findall(".//a:t", NS)
                            )
                        else:
                            value = value_node.text if value_node is not None else ""
                        if cell.attrib.get("t") == "s" and value != "":
                            value = shared[int(value)]
                        row_values[column] = scalar(value)
                    rows[int(row.attrib["r"])] = row_values
                self.sheets[name] = rows

    def rows(self, name: str) -> dict[int, dict[str, Any]]:
        if name not in self.sheets:
            raise KeyError(f"source sheet not found: {name}")
        return self.sheets[name]


def find_header(rows: dict[int, dict[str, Any]]) -> int:
    for number, values in sorted(rows.items()):
        if str(values.get("A", "")).strip() == "序号":
            return number
    raise ValueError("could not find a row whose A cell is 序号")


def data_rows(rows: dict[int, dict[str, Any]], header: int) -> list[dict[str, Any]]:
    result = []
    for number in sorted(rows):
        if number <= header:
            continue
        row = rows[number]
        if str(row.get("A", "")).strip() == "":
            continue
        row = dict(row)
        row["__source_row__"] = number
        result.append(row)
    return result


def template_time_map(ws, header: int) -> dict[str, datetime]:
    grouped: dict[str, set[datetime]] = defaultdict(set)
    for number in range(header + 1, ws.max_row + 1):
        value = excel_datetime(ws.cell(number, 14).value)
        if value:
            grouped[value.date().isoformat()].add(value)
    conflicts = {date: sorted(values) for date, values in grouped.items() if len(values) > 1}
    if conflicts:
        raise ValueError(f"template has multiple calibration times for dates: {conflicts}")
    return {date: next(iter(values)) for date, values in grouped.items()}


def format_import_time(value: datetime, kind: str, template_value: Any = "") -> str:
    """Match the existing template's text convention when it is a text cell."""
    template_text = str(template_value or "")
    if "-" in template_text and re.search(r"\d{4}-\d{2}-\d{2}", template_text):
        return value.strftime("%Y-%m-%d %H:%M:%S")
    if kind == "application" and not template_text:
        return value.strftime("%Y-%m-%d %H:%M:%S")
    return f"{value.year}/{value.month}/{value.day} {value.hour}:{value.minute:02d}:{value.second:02d}"


def validate_time(value: datetime, label: str, errors: list[str]) -> None:
    if not value:
        errors.append(f"{label}: missing or unparseable time")
        return
    if not (value.hour == 7 and 30 <= value.minute <= 59):
        errors.append(f"{label}: calibration time outside 07:30:00-07:59:59 ({value})")


def extract_curve_groups(
    source: TencentXlsxReader,
    sheet_name: str | None,
    detection_batches: list[str],
) -> tuple[dict[tuple[str, str], list[tuple[float, float]]], dict[str, str], str]:
    candidates = [sheet_name] if sheet_name else [name for name in source.sheets if "主曲线" in name]
    if not candidates:
        raise ValueError("no main-curve sheet was found")
    selected = candidates[0]
    rows = source.rows(selected)
    batch_row_number = next(
        (
            number for number, row in sorted(rows.items())
            if sum(bool(re.fullmatch(r"批次\d+", str(value).strip())) for value in row.values()) >= 2
        ),
        None,
    )
    if batch_row_number is None:
        raise ValueError(f"could not identify batch header row in main-curve sheet {selected}")
    batch_row = rows[batch_row_number]
    curve_columns = [
        column for column, value in batch_row.items()
        if re.fullmatch(r"批次\d+", str(value).strip())
    ]
    curve_columns.sort(key=col_index)
    all_labels = sorted(
        {str(batch_row[column]).strip() for column in curve_columns},
        key=lambda value: int(re.search(r"\d+", value).group()),
    )
    if len(all_labels) < len(detection_batches):
        raise ValueError(
            f"cannot infer detection-batch/main-curve mapping: detection={detection_batches}, curve={all_labels}"
        )
    labels = all_labels[:len(detection_batches)]
    curve_columns = [column for column in curve_columns if str(batch_row[column]).strip() in labels]
    batch_map = dict(zip(sorted(detection_batches), labels))
    date_by_column: dict[str, str] = {}
    for number in sorted(rows):
        if number >= batch_row_number:
            break
        dated = []
        for column, value in rows[number].items():
            parsed = excel_datetime(value)
            if parsed and 2020 <= parsed.year <= 2100:
                dated.append((col_index(column), parsed.date().isoformat()))
        if len(dated) >= 2:
            dated.sort()
            for column in curve_columns:
                position = col_index(column)
                prior = [date for date_column, date in dated if date_column <= position]
                if prior:
                    date_by_column[column] = prior[-1]
            break
    if not date_by_column:
        raise ValueError(f"could not identify main-curve dates in sheet {selected}")
    points_by_label: dict[tuple[str, str], list[tuple[float, float]]] = defaultdict(list)
    for number in sorted(rows):
        if number <= batch_row_number:
            continue
        x_value = rows[number].get("B", "")
        if not isinstance(x_value, (int, float)):
            continue
        for column in curve_columns:
            y_value = rows[number].get(column, "")
            if isinstance(y_value, (int, float)) and column in date_by_column:
                points_by_label[(str(batch_row[column]).strip(), date_by_column[column])].append(
                    (float(x_value), float(y_value))
                )
    groups: dict[tuple[str, str], list[tuple[float, float]]] = {}
    for detection_batch, curve_label in batch_map.items():
        for (label, date), points in points_by_label.items():
            if label == curve_label and len(points) >= 4:
                groups[(detection_batch, date)] = points
    return groups, batch_map, selected


def run_elisa_groups(
    records: list[dict[str, Any]],
    curves: dict[tuple[str, str], list[tuple[float, float]]],
    executable: Path,
    checkpoint_dir: Path,
    force: bool,
) -> dict[int, dict[str, Any]]:
    if sha256(executable) != EXPECTED_SHA256:
        raise ValueError("ELISACalc executable hash mismatch")
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        needs_gui = force or record.get("V", "") == "" or record.get("W", "") == ""
        if not needs_gui:
            continue
        calibration = excel_datetime(record.get("N"))
        if not calibration:
            raise ValueError(f"source row {record['__source_row__']}: invalid main-curve date")
        group = (str(record.get("J", "")).strip(), calibration.date().isoformat())
        grouped[group].append(record)
    checkpoint_dir.mkdir(parents=True, exist_ok=True)
    results: dict[int, dict[str, Any]] = {}
    manifest: dict[str, Any] = {"software_sha256": EXPECTED_SHA256, "groups": []}
    def record_x(record: dict[str, Any]) -> float:
        value = record.get("V", "")
        return float(value if value != "" else record.get("G"))

    for (batch, date), members in sorted(grouped.items()):
        points = curves.get((batch, date))
        if not points:
            raise ValueError(f"no valid main curve for detection batch {batch} on {date}")
        # ELISACalc accepts a vector, but fitting the same X more than once is
        # unnecessary.  Keep the first-seen order and restore the values below.
        x_values = [record_x(record) for record in members]
        unique_x_values = list(dict.fromkeys(x_values))
        signature_input = {
            "software_sha256": EXPECTED_SHA256,
            "batch": batch,
            "main_curve_date": date,
            "model": "Logistic曲线拟合 (四参数)",
            "x_transform": "不转换",
            "y_transform": "对数(10为底)",
            "curve_points": points,
            "x_values": unique_x_values,
        }
        signature = hashlib.sha256(
            json.dumps(signature_input, ensure_ascii=False, sort_keys=True).encode("utf-8")
        ).hexdigest()
        group_hash = hashlib.sha256(f"{batch}\0{date}".encode("utf-8")).hexdigest()[:12]
        safe_group = re.sub(r"[^0-9A-Za-z_.-]+", "_", f"{batch}_{date}").strip("_")
        safe_group = f"{safe_group or date}_{group_hash}"
        checkpoint = checkpoint_dir / f"{safe_group}.json"
        payload: dict[str, Any] | None = None
        if checkpoint.exists():
            cached = json.loads(checkpoint.read_text(encoding="utf-8"))
            if cached.get("status") == "success" and cached.get("signature") == signature:
                payload = cached
        if payload is None:
            last_error: Exception | None = None
            for attempt in (1, 2):
                try:
                    with ElisaGui(executable) as app:
                        app.fit(points)
                        equation_report, parameters = app.equation_report()
                        raw_y, copied = app.calculate_y_batch(unique_x_values)
                    payload = {
                        **signature_input,
                        "status": "success",
                        "signature": signature,
                        "attempt": attempt,
                        "fit_parameters": parameters,
                        "equation_report": equation_report,
                        "copied_output": copied,
                        "raw_y_values": raw_y,
                        "rounded_y_values": [round_emission(value) for value in raw_y],
                    }
                    temporary = checkpoint.with_suffix(".tmp")
                    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
                    temporary.replace(checkpoint)
                    break
                except Exception as error:
                    last_error = error
                    failure = {**signature_input, "status": "failed", "attempt": attempt, "error": repr(error)}
                    checkpoint.with_name(f"{checkpoint.stem}_failed.json").write_text(
                        json.dumps(failure, ensure_ascii=False, indent=2), encoding="utf-8"
                    )
            if payload is None:
                raise RuntimeError(f"ELISACalc group {batch}/{date} failed twice: {last_error!r}")
        y_by_x = {
            float(x): (raw, rounded)
            for x, raw, rounded in zip(
                payload["x_values"], payload["raw_y_values"], payload["rounded_y_values"]
            )
        }
        for member in members:
            raw_y, rounded_y = y_by_x[record_x(member)]
            results[int(member["__source_row__"])] = {
                "x": record_x(member),
                "raw_y": raw_y,
                "y": rounded_y,
                "batch": batch,
                "date": date,
                "parameters": payload["fit_parameters"],
                "checkpoint": str(checkpoint),
            }
        manifest["groups"].append({"batch": batch, "date": date, "checkpoint": str(checkpoint)})
        (checkpoint_dir / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    return results


def process(
    source_path: Path,
    template_path: Path,
    output_path: Path,
    source_sheet: str,
    template_sort_sheet: str,
    template_import_sheet: str,
    recalculation_mode: str,
    curve_sheet: str | None,
    elisa_exe: Path,
    checkpoint_dir: Path,
) -> dict[str, Any]:
    source = TencentXlsxReader(source_path)
    source_rows = source.rows(source_sheet)
    source_header = find_header(source_rows)
    records = data_rows(source_rows, source_header)
    if not records:
        raise ValueError(f"no data rows found in source sheet {source_sheet}")
    if recalculation_mode == "precomputed" and any(
        row.get("V", "") == "" or row.get("W", "") == "" for row in records
    ):
        raise ValueError("source sheet has missing V/W results; use --recalculation-mode missing")

    gui_results: dict[int, dict[str, Any]] = {}
    curve_batch_map: dict[str, str] = {}
    selected_curve_sheet = ""
    if recalculation_mode in {"missing", "force"}:
        detection_batches = sorted({str(row.get("J", "")).strip() for row in records})
        curves, curve_batch_map, selected_curve_sheet = extract_curve_groups(
            source, curve_sheet, detection_batches
        )
        gui_results = run_elisa_groups(
            records, curves, elisa_exe, checkpoint_dir, recalculation_mode == "force"
        )

    workbook = load_workbook(template_path)
    sort_ws = workbook[template_sort_sheet]
    import_ws = workbook[template_import_sheet]
    sort_header = find_header({
        row: {col_name(col): sort_ws.cell(row, col).value for col in range(1, sort_ws.max_column + 1)}
        for row in range(1, sort_ws.max_row + 1)
    })
    import_header = find_header({
        row: {col_name(col): import_ws.cell(row, col).value for col in range(1, import_ws.max_column + 1)}
        for row in range(1, import_ws.max_row + 1)
    })
    approved_times = template_time_map(sort_ws, sort_header)
    errors: list[str] = []
    warnings: list[str] = []
    generated: list[dict[str, Any]] = []
    trace: list[dict[str, Any]] = []

    for index, source_row in enumerate(records):
        row_number = sort_header + 1 + index
        detection_time = excel_datetime(source_row.get("L"))
        completion_time = excel_datetime(source_row.get("M"))
        source_calibration = excel_datetime(source_row.get("N"))
        if not detection_time or not completion_time:
            errors.append(f"source row {source_row['__source_row__']}: invalid application/completion time")
        date_key = source_calibration.date().isoformat() if source_calibration else ""
        calibration_time = approved_times.get(date_key, source_calibration)
        if calibration_time:
            validate_time(calibration_time, f"source row {source_row['__source_row__']}", errors)
        else:
            errors.append(f"source row {source_row['__source_row__']}: no calibration time")
        gui = gui_results.get(int(source_row["__source_row__"]))
        if gui:
            result_value = gui["x"]
            emission_value = gui["y"]
            recalculation_source = "ELISACalc.exe GUI (four-parameter logistic; Y log10)"
            fit_parameters = json.dumps(gui["parameters"], ensure_ascii=False, sort_keys=True)
        else:
            result_value = source_row.get("V", "")
            emission_value = source_row.get("W", "")
            recalculation_source = "source-VW (precomputed; ELISACalc not invoked)"
            fit_parameters = ""
        if result_value == "" or emission_value == "":
            errors.append(f"source row {source_row['__source_row__']}: missing recalculation result")
        values = {
            "A": source_row.get("A", ""),
            "B": source_row.get("B", ""),
            "C": source_row.get("C", ""),
            "D": source_row.get("D", ""),
            "E": source_row.get("E", ""),
            "F": source_row.get("F", ""),
            "G": result_value,
            "H": source_row.get("H", ""),
            "I": emission_value,
            "J": source_row.get("J", ""),
            "K": source_row.get("K", ""),
            "L": detection_time,
            "M": completion_time,
            "N": calibration_time,
        }
        generated.append(values)
        trace.append({
            "source_row": source_row["__source_row__"],
            "detection_batch": source_row.get("J", ""),
            "detection_date": detection_time.date().isoformat() if detection_time else "",
            "main_curve_date": calibration_time.date().isoformat() if calibration_time else "",
            "main_curve_batch": source_row.get("J", ""),
            "recalculation_source": recalculation_source,
            "x_value": result_value,
            "y_value": gui["raw_y"] if gui else emission_value,
            "emission_value": emission_value,
            "model": "Logistic曲线拟合 (四参数); X不转换; Y对数(10为底)" if gui else "",
            "fit_parameters": fit_parameters,
        })
        for column, value in values.items():
            sort_ws.cell(row_number, col_index(column)).value = value

    # Clear stale rows while preserving the template's row formatting.
    for row_number in range(sort_header + 1 + len(generated), sort_ws.max_row + 1):
        for column in range(1, 15):
            sort_ws.cell(row_number, column).value = None

    for index, values in enumerate(generated):
        row_number = import_header + 1 + index
        mapping = {
            "A": values["A"], "B": values["B"], "C": values["D"], "D": values["G"],
            "E": values["H"], "F": values["I"], "G": values["J"], "H": values["K"],
            "I": format_import_time(values["L"], "application", import_ws.cell(row_number, 9).value),
            "J": format_import_time(values["M"], "completion", import_ws.cell(row_number, 10).value),
            "K": format_import_time(values["N"], "calibration", import_ws.cell(row_number, 11).value),
        }
        for column, value in mapping.items():
            import_ws.cell(row_number, col_index(column)).value = value
    for row_number in range(import_header + 1 + len(generated), import_ws.max_row + 1):
        for column in range(1, 12):
            import_ws.cell(row_number, column).value = None

    daily: dict[str, dict[str, datetime]] = {}
    for values in generated:
        if not values["L"] or not values["M"]:
            continue
        key = values["L"].date().isoformat()
        if key not in daily:
            daily[key] = {"application": values["L"], "completion": values["M"]}
        else:
            daily[key]["application"] = min(daily[key]["application"], values["L"])
            daily[key]["completion"] = max(daily[key]["completion"], values["M"])
    summary_slots = [
        row for row in range(1, sort_header)
        if any(sort_ws.cell(row, column).value not in (None, "") for column in range(16, 20))
    ]
    if len(summary_slots) < len(daily):
        errors.append(
            f"daily summary has {len(summary_slots)} template slots for {len(daily)} detection dates"
        )
    else:
        for slot, (date, times) in zip(summary_slots, sorted(daily.items())):
            sort_ws.cell(slot, 16).value = datetime.fromisoformat(date)
            sort_ws.cell(slot, 18).value = (
                f"{times['application'].strftime('%H:%M')}~{times['completion'].strftime('%H:%M')}"
            )
        for slot in summary_slots[len(daily):]:
            for column in range(16, 20):
                sort_ws.cell(slot, column).value = None

    # Blocking checks on the generated workbook's logical contract.
    calibration_by_date: dict[str, set[datetime]] = defaultdict(set)
    for values in generated:
        if values["N"]:
            calibration_by_date[values["N"].date().isoformat()].add(values["N"])
    for date, times in calibration_by_date.items():
        if len(times) != 1:
            errors.append(f"calibration time is not uniform for {date}: {sorted(times)}")
    if len(generated) != len(records):
        errors.append(f"row count mismatch: source={len(records)} output={len(generated)}")
    for slot, (date, times) in zip(summary_slots, sorted(daily.items())):
        expected_range = f"{times['application'].strftime('%H:%M')}~{times['completion'].strftime('%H:%M')}"
        actual_date = excel_datetime(sort_ws.cell(slot, 16).value)
        if not actual_date or actual_date.date().isoformat() != date:
            errors.append(f"daily summary row {slot}: date mismatch")
        if sort_ws.cell(slot, 18).value != expected_range:
            errors.append(f"daily summary row {slot}: time range mismatch")

    report = {
        "status": "blocked" if errors else "passed",
        "source": str(source_path),
        "template": str(template_path),
        "output": str(output_path),
        "source_sheet": source_sheet,
        "source_header_row": source_header,
        "sorting_sheet": template_sort_sheet,
        "sorting_header_row": sort_header,
        "import_sheet": template_import_sheet,
        "import_header_row": import_header,
        "rows": len(generated),
        "mapping": (
            "A-F,H,J-K,L-M,N from source; G/I from source V/W or ELISACalc four-parameter GUI "
            "according to recalculation mode; import mapped from generated sorting rows"
        ),
        "trace_rows": len(trace),
        "recalculation_mode": recalculation_mode,
        "elisa_gui_rows": len(gui_results),
        "elisa_sha256": EXPECTED_SHA256 if gui_results else "",
        "curve_sheet": selected_curve_sheet,
        "curve_batch_map": curve_batch_map,
        "checkpoint_dir": str(checkpoint_dir) if gui_results else "",
        "daily_summary": {
            date: f"{times['application'].strftime('%H:%M')}~{times['completion'].strftime('%H:%M')}"
            for date, times in sorted(daily.items())
        },
        "errors": errors,
        "warnings": warnings,
        "calibration_times": {date: sorted(str(t) for t in times) for date, times in calibration_by_date.items()},
    }
    if not errors:
        workbook.save(output_path)
        trace_path = output_path.with_name(f"{output_path.stem}_回算追溯.csv")
        with trace_path.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(trace[0]))
            writer.writeheader()
            writer.writerows(trace)
        report["trace"] = str(trace_path)
    workbook.close()
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--template", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--source-sheet", default="校准品序号排序")
    parser.add_argument("--template-sort-sheet", default="排序表")
    parser.add_argument("--template-import-sheet", default="导入表")
    parser.add_argument("--recalculation-mode", choices=("precomputed", "missing", "force"), default="force")
    parser.add_argument("--curve-sheet")
    parser.add_argument("--elisa-exe", type=Path, default=Path(__file__).parents[1] / "assets" / "ELISACalc.exe")
    parser.add_argument("--checkpoint-dir", type=Path)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    report = process(
        args.source, args.template, args.output,
        args.source_sheet, args.template_sort_sheet, args.template_import_sheet,
        args.recalculation_mode, args.curve_sheet, args.elisa_exe,
        args.checkpoint_dir or args.output.with_name(f"{args.output.stem}_ELISA断点"),
    )
    report_path = args.report or args.output.with_name(f"{args.output.stem}_核验.json")
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["status"] == "passed" else 2


if __name__ == "__main__":
    raise SystemExit(main())
