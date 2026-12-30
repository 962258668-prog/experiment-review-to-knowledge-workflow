#!/usr/bin/env python3
"""Patch cell values in an XLSX archive while preserving Tencent workbook styles."""

from __future__ import annotations

import tempfile
import zipfile
import os
from datetime import datetime
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

from process_calibration_qc import CELL_RE, EXCEL_EPOCH, MAIN_NS, NS, REL_NS, col_index


XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"
ET.register_namespace("", MAIN_NS)
ET.register_namespace("r", REL_NS)


def sheet_paths(archive: zipfile.ZipFile) -> dict[str, str]:
    workbook = ET.fromstring(archive.read("xl/workbook.xml"))
    rels = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
    targets = {node.attrib["Id"]: node.attrib["Target"] for node in rels}
    result = {}
    for sheet in workbook.find("a:sheets", NS):
        target = targets[sheet.attrib[f"{{{REL_NS}}}id"]]
        result[sheet.attrib["name"]] = target if target.startswith("xl/") else f"xl/{target}"
    return result


def _find_or_create_row(sheet_data: ET.Element, row_number: int) -> ET.Element:
    for row in sheet_data.findall("a:row", NS):
        current = int(row.attrib["r"])
        if current == row_number:
            return row
        if current > row_number:
            created = ET.Element(f"{{{MAIN_NS}}}row", {"r": str(row_number)})
            sheet_data.insert(list(sheet_data).index(row), created)
            return created
    created = ET.SubElement(sheet_data, f"{{{MAIN_NS}}}row", {"r": str(row_number)})
    return created


def _find_or_create_cell(row: ET.Element, coordinate: str) -> ET.Element:
    target_column = CELL_RE.fullmatch(coordinate).group(1)
    for cell in row.findall("a:c", NS):
        current = CELL_RE.fullmatch(cell.attrib["r"]).group(1)
        if current == target_column:
            return cell
        if col_index(current) > col_index(target_column):
            created = ET.Element(f"{{{MAIN_NS}}}c", {"r": coordinate})
            row.insert(list(row).index(cell), created)
            return created
    return ET.SubElement(row, f"{{{MAIN_NS}}}c", {"r": coordinate})


def _write_value(cell: ET.Element, value: Any) -> None:
    for child in list(cell):
        cell.remove(child)
    cell.attrib.pop("t", None)
    if value is None or value == "":
        return
    if isinstance(value, bool):
        cell.attrib["t"] = "b"
        ET.SubElement(cell, f"{{{MAIN_NS}}}v").text = "1" if value else "0"
        return
    # Tencent's reviewed sorting sheets store time fields as text.  Keeping
    # the same representation avoids Excel displaying the serial number when
    # the preserved cell style is General rather than a date number format.
    if isinstance(value, datetime):
        cell.attrib["t"] = "inlineStr"
        inline = ET.SubElement(cell, f"{{{MAIN_NS}}}is")
        text = ET.SubElement(inline, f"{{{MAIN_NS}}}t")
        text.text = value.strftime("%Y-%m-%d %H:%M:%S")
        return
    if isinstance(value, (int, float)):
        ET.SubElement(cell, f"{{{MAIN_NS}}}v").text = format(value, ".15g")
        return
    cell.attrib["t"] = "inlineStr"
    inline = ET.SubElement(cell, f"{{{MAIN_NS}}}is")
    text = ET.SubElement(inline, f"{{{MAIN_NS}}}t")
    rendered = str(value)
    if rendered != rendered.strip():
        text.attrib[XML_SPACE] = "preserve"
    text.text = rendered


def patch_workbook(
    template: Path,
    output: Path,
    updates: dict[str, dict[str, Any]],
) -> None:
    if template.resolve() == output.resolve():
        raise ValueError("输出文件不得覆盖模板")
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(template) as source:
        paths = sheet_paths(source)
        missing = sorted(set(updates) - set(paths))
        if missing:
            raise ValueError(f"模板缺少待写工作表：{missing}")
        replacements = {}
        for sheet_name, cells in updates.items():
            root = ET.fromstring(source.read(paths[sheet_name]))
            sheet_data = root.find("a:sheetData", NS)
            if sheet_data is None:
                raise ValueError(f"{sheet_name} 缺少 sheetData")
            row_index = {
                int(row.attrib["r"]): row
                for row in sheet_data.findall("a:row", NS)
            }
            cell_index = {
                row_number: {
                    CELL_RE.fullmatch(cell.attrib["r"]).group(1): cell
                    for cell in row.findall("a:c", NS)
                }
                for row_number, row in row_index.items()
            }
            for coordinate, value in cells.items():
                match = CELL_RE.fullmatch(coordinate)
                if not match:
                    raise ValueError(f"无效目标单元格：{sheet_name}!{coordinate}")
                row_number = int(match.group(2))
                column = match.group(1)
                row = row_index.get(row_number)
                if row is None:
                    row = _find_or_create_row(sheet_data, row_number)
                    row_index[row_number] = row
                    cell_index[row_number] = {}
                cell = cell_index[row_number].get(column)
                if cell is None:
                    cell = _find_or_create_cell(row, coordinate)
                    cell_index[row_number][column] = cell
                _write_value(cell, value)
            replacements[paths[sheet_name]] = ET.tostring(root, encoding="utf-8", xml_declaration=True)
        fd, temporary_name = tempfile.mkstemp(prefix="xlsx-patch-", suffix=".xlsx", dir=output.parent)
        os.close(fd)
        Path(temporary_name).unlink(missing_ok=True)
        temporary = Path(temporary_name)
        try:
            with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED) as target:
                for item in source.infolist():
                    target.writestr(item, replacements.get(item.filename, source.read(item.filename)))
            temporary.replace(output)
        finally:
            temporary.unlink(missing_ok=True)
