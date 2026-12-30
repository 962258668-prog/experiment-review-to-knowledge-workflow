#!/usr/bin/env python3
"""Windows adapter for the bundled ELISACalc GUI program.

The application is a Delphi GUI with no documented command-line protocol.  This
module deliberately exposes the observed clipboard/button protocol separately
from the workbook processor so it can be probed and verified before a result is
used in an IVD data deliverable.
"""

from __future__ import annotations

import argparse
import csv
import ctypes
import hashlib
import io
import json
import os
import re
import subprocess
import time
from ctypes import wintypes
from pathlib import Path
from typing import Iterable


EXPECTED_SHA256 = "B2D7D9526B99A761FE49F8DF76D99234DC4DB807411154E853DDBEAB5D22EAA1"
BM_CLICK = 0x00F5
WM_CLOSE = 0x0010
CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0002
CB_GETCOUNT = 0x0146
CB_GETLBTEXT = 0x0148
CB_SETCURSEL = 0x014E
WM_COMMAND = 0x0111
CBN_SELCHANGE = 1
WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
VK_HOME = 0x24
VK_DOWN = 0x28
VK_RETURN = 0x0D


if os.name != "nt":
    raise RuntimeError("ELISACalc GUI automation is only available on Windows")


user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

EnumWindowsProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
EnumChildProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
user32.EnumWindows.argtypes = [EnumWindowsProc, wintypes.LPARAM]
user32.EnumChildWindows.argtypes = [wintypes.HWND, EnumChildProc, wintypes.LPARAM]
user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.SetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPCWSTR]
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.GetParent.argtypes = [wintypes.HWND]
user32.GetParent.restype = wintypes.HWND
user32.GetDlgCtrlID.argtypes = [wintypes.HWND]
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.SendMessageW.restype = ctypes.c_ssize_t
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.OpenClipboard.argtypes = [wintypes.HWND]
user32.EmptyClipboard.argtypes = []
user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
user32.SetClipboardData.restype = wintypes.HANDLE
user32.GetClipboardData.argtypes = [wintypes.UINT]
user32.GetClipboardData.restype = wintypes.HANDLE
user32.CloseClipboard.argtypes = []
kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalLock.restype = ctypes.c_void_p
kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest().upper()


def verify_executable(path: Path) -> None:
    actual = sha256(path)
    if actual != EXPECTED_SHA256:
        raise ValueError(f"ELISACalc hash mismatch: expected {EXPECTED_SHA256}, got {actual}")


def _text(hwnd: int, getter) -> str:
    length = getter(hwnd)
    buffer = ctypes.create_unicode_buffer(max(1, length + 1))
    if getter is user32.GetWindowTextLengthW:
        user32.GetWindowTextW(hwnd, buffer, len(buffer))
    else:
        user32.GetClassNameW(hwnd, buffer, len(buffer))
    return buffer.value


def window_text(hwnd: int) -> str:
    length = user32.GetWindowTextLengthW(hwnd)
    buffer = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buffer, len(buffer))
    return buffer.value


def class_name(hwnd: int) -> str:
    buffer = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buffer, len(buffer))
    return buffer.value


def window_rect(hwnd: int) -> tuple[int, int, int, int]:
    rect = wintypes.RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        raise ctypes.WinError(ctypes.get_last_error())
    return rect.left, rect.top, rect.right, rect.bottom


def _window_pid(hwnd: int) -> int:
    process_id = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(process_id))
    return process_id.value


def top_windows(process_id: int) -> list[int]:
    found: list[int] = []

    @EnumWindowsProc
    def callback(hwnd, _lparam):
        if _window_pid(hwnd) == process_id:
            found.append(hwnd)
        return True

    user32.EnumWindows(callback, 0)
    return found


def child_windows(parent: int) -> list[dict[str, int | str]]:
    found: list[dict[str, int | str]] = []

    @EnumChildProc
    def callback(hwnd, _lparam):
        found.append({"handle": int(hwnd), "class": class_name(hwnd), "text": window_text(hwnd)})
        return True

    user32.EnumChildWindows(parent, callback, 0)
    return found


def combo_items(hwnd: int) -> list[str]:
    count = user32.SendMessageW(hwnd, CB_GETCOUNT, 0, 0)
    if count < 0:
        return []
    items = []
    for index in range(count):
        buffer = ctypes.create_unicode_buffer(512)
        user32.SendMessageW(hwnd, CB_GETLBTEXT, index, ctypes.addressof(buffer))
        items.append(buffer.value)
    return items


def select_combo_index(hwnd: int, index: int) -> None:
    # VCL model selection has an OnChange handler that CB_SETCURSEL alone does
    # not trigger. Keyboard messages exercise the same path as a user choice.
    for key in [VK_HOME, *([VK_DOWN] * index), VK_RETURN]:
        user32.SendMessageW(hwnd, WM_KEYDOWN, key, 0)
        user32.SendMessageW(hwnd, WM_KEYUP, key, 0)


def set_clipboard_text(text: str) -> None:
    # Use Win32 directly. PowerShell Set-Clipboard normalizes input arrays and
    # cannot reliably preserve the tab/CRLF matrix required by this Delphi grid.
    encoded = (text + "\0").encode("utf-16-le")
    # Clipboard ownership can briefly remain with Excel or a user action.
    # Allow a few seconds for the lock to clear before treating the paste as failed.
    for _ in range(60):
        if user32.OpenClipboard(None):
            break
        time.sleep(0.05)
    else:
        raise RuntimeError("cannot open clipboard")
    try:
        if not user32.EmptyClipboard():
            raise ctypes.WinError(ctypes.get_last_error())
        memory = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(encoded))
        if not memory:
            raise ctypes.WinError(ctypes.get_last_error())
        target = kernel32.GlobalLock(memory)
        if not target:
            raise ctypes.WinError(ctypes.get_last_error())
        ctypes.memmove(target, encoded, len(encoded))
        kernel32.GlobalUnlock(memory)
        if not user32.SetClipboardData(CF_UNICODETEXT, memory):
            raise ctypes.WinError(ctypes.get_last_error())
    finally:
        user32.CloseClipboard()


def get_clipboard_text() -> str:
    for _ in range(20):
        if user32.OpenClipboard(None):
            break
        time.sleep(0.05)
    else:
        raise RuntimeError("cannot open clipboard")
    try:
        memory = user32.GetClipboardData(CF_UNICODETEXT)
        if not memory:
            return ""
        source = kernel32.GlobalLock(memory)
        if not source:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            return ctypes.wstring_at(source)
        finally:
            kernel32.GlobalUnlock(memory)
    finally:
        user32.CloseClipboard()


def matrix_text(points: Iterable[tuple[float, float]]) -> str:
    rows = []
    for x_value, y_value in points:
        rows.append(f"{x_value:g}\t{y_value:g}")
    return "\r\n".join(rows)


class ElisaGui:
    def __init__(self, executable: Path, startup_timeout: float = 10.0):
        verify_executable(executable)
        self.executable = executable
        self.process = subprocess.Popen([str(executable)], cwd=str(executable.parent))
        self.main_window = self._wait_for_main_window(startup_timeout)
        deadline = time.monotonic() + startup_timeout
        while time.monotonic() < deadline:
            edits = [control for control in self.controls() if control["class"] == "TEdit"]
            x_edits = [control for control in edits if control["text"] == "X 值"]
            y_edits = [control for control in edits if control["text"] == "Y 值"]
            if x_edits and y_edits:
                self.x_edit = int(x_edits[0]["handle"])
                self.y_edit = int(y_edits[0]["handle"])
                break
            time.sleep(0.1)
        else:
            self.close()
            raise TimeoutError("ELISACalc X/Y input controls did not initialize")

    def _wait_for_main_window(self, timeout: float) -> int:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self.process.poll() is not None:
                raise RuntimeError(f"ELISACalc terminated with {self.process.returncode}")
            for hwnd in top_windows(self.process.pid):
                if class_name(hwnd) == "TMainForm" and "ELISA Calc" in window_text(hwnd):
                    return hwnd
            time.sleep(0.1)
        raise TimeoutError("ELISACalc main window did not appear")

    def controls(self) -> list[dict[str, int | str]]:
        controls = child_windows(self.main_window)
        for control in controls:
            control["rect"] = window_rect(int(control["handle"]))
            if control["class"] == "TComboBox":
                control["items"] = combo_items(int(control["handle"]))
        return controls

    def select_combo_item(self, text: str) -> None:
        for control in self.controls():
            items = control.get("items", [])
            if text in items:
                select_combo_index(int(control["handle"]), items.index(text))
                return
        raise LookupError(f"combo item not found: {text!r}; controls={self.controls()!r}")

    def select_axis_transform(self, axis: str, text: str) -> None:
        transform_boxes = [
            control for control in self.controls()
            if control["class"] == "TComboBox" and "对数(10为底)" in control.get("items", [])
        ]
        if len(transform_boxes) != 2:
            raise LookupError(f"expected two transform combo boxes, got {transform_boxes!r}")
        transform_boxes.sort(key=lambda control: control["rect"][0])
        selected = transform_boxes[0 if axis.upper() == "X" else 1]
        items = selected["items"]
        if text not in items:
            raise LookupError(f"transform item not found: {text!r}")
        select_combo_index(int(selected["handle"]), items.index(text))

    def click(self, label: str) -> None:
        for control in self.controls():
            if control["text"] == label:
                user32.PostMessageW(int(control["handle"]), BM_CLICK, 0, 0)
                return
        raise LookupError(f"button not found: {label!r}; controls={self.controls()!r}")

    def paste_matrix(self, points: Iterable[tuple[float, float]]) -> str:
        payload = matrix_text(points)
        set_clipboard_text(payload)
        self.click("粘贴(&P)")
        time.sleep(0.3)
        return payload

    def fit(
        self,
        points: Iterable[tuple[float, float]],
        model: str = "Logistic曲线拟合 (四参数)",
        x_transform: str = "不转换",
        y_transform: str = "对数(10为底)",
    ) -> None:
        self.select_combo_item(model)
        self.select_axis_transform("X", x_transform)
        self.select_axis_transform("Y", y_transform)
        self.paste_matrix(points)
        self.click("回归/拟合(&R)")
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            labels = {str(control["text"]) for control in self.controls()}
            if "由X计算Y" in labels and "由Y计算X" in labels:
                return
            time.sleep(0.1)
        states = [
            {"class": class_name(hwnd), "text": window_text(hwnd), "children": child_windows(hwnd)}
            for hwnd in top_windows(self.process.pid)
        ]
        raise RuntimeError(f"ELISACalc fit did not complete: {states!r}")

    def equation_report(self) -> tuple[str, dict[str, float]]:
        self.click("回归方程(&R)")
        deadline = time.monotonic() + 3
        report = ""
        while time.monotonic() < deadline:
            self.click("复制(&C)")
            time.sleep(0.1)
            report = get_clipboard_text()
            if "四参数Logistic曲线拟合" in report:
                break
        else:
            raise RuntimeError(f"unexpected regression model report: {report[:200]!r}")
        parameters = {}
        for name in ("A", "B", "C", "D", "r^2"):
            match = re.search(rf"^{re.escape(name)}\s*=\s*([-+0-9.eE]+)\s*$", report, re.MULTILINE)
            if not match:
                raise RuntimeError(f"missing regression parameter {name} in equation report")
            parameters[name] = float(match.group(1))
        self.click("曲线(&R)")
        time.sleep(0.2)
        return report, parameters

    def calculate_y_batch(self, x_values: Iterable[float]) -> tuple[list[float], str]:
        requested = [float(value) for value in x_values]
        if not requested:
            raise ValueError("no X values were supplied")
        self.click("由X计算Y")
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            if any(control["text"] == "计算(&L)" for control in self.controls()):
                break
            time.sleep(0.05)
        else:
            raise TimeoutError("ELISACalc did not enter X-to-Y calculation mode")
        set_clipboard_text("\r\n".join(f"{value:g}" for value in requested))
        self.click("粘贴(&P)")
        time.sleep(0.2)
        self.click("计算(&L)")
        deadline = time.monotonic() + 5
        copied = ""
        rows: list[list[str]] = []
        while time.monotonic() < deadline:
            self.click("复制(&C)")
            time.sleep(0.1)
            copied = get_clipboard_text()
            rows = list(csv.reader(io.StringIO(copied), delimiter="\t"))
            data_rows = [row for row in rows[1:] if any(field.strip() for field in row)] if rows else []
            if rows and rows[0][:2] == ["X值", "Y值"] and len(data_rows) == len(requested):
                break
        else:
            raise RuntimeError(f"ELISACalc calculation output did not stabilize: {copied[:200]!r}")
        if not rows or rows[0][:2] != ["X值", "Y值"]:
            raise RuntimeError(f"unexpected ELISACalc calculation output: {copied[:200]!r}")
        data = [row for row in rows[1:] if any(field.strip() for field in row)]
        if len(data) != len(requested):
            raise RuntimeError(f"ELISACalc returned {len(data)} rows for {len(requested)} X values")
        calculated: list[float] = []
        for index, (expected, row) in enumerate(zip(requested, data), start=1):
            if len(row) < 2:
                raise RuntimeError(f"ELISACalc output row {index} has fewer than two columns: {row!r}")
            observed_x = float(row[0].replace(",", ""))
            # ELISACalc displays pasted X values at one decimal place in the
            # copied result table (for example 10126.56 -> 10126.6), while the
            # calculation itself still uses the pasted value. Compare within
            # the display quantum and retain the requested X in traceability.
            if abs(observed_x - expected) > max(0.051, abs(expected) * 1e-9):
                raise RuntimeError(f"ELISACalc X mismatch on row {index}: expected {expected}, got {observed_x}")
            calculated.append(float(row[1].replace(",", "")))
        return calculated, copied

    def close(self) -> None:
        if getattr(self, "main_window", None):
            user32.PostMessageW(self.main_window, WM_CLOSE, 0, 0)
        try:
            deadline = time.monotonic() + 3
            while self.process.poll() is None and time.monotonic() < deadline:
                for hwnd in top_windows(self.process.pid):
                    for control in child_windows(hwnd):
                        if control["text"] in {"是(&Y)", "确定", "确定(&Y)"}:
                            user32.PostMessageW(int(control["handle"]), BM_CLICK, 0, 0)
                time.sleep(0.1)
            self.process.wait(timeout=0.1)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait(timeout=3)

    def __enter__(self) -> "ElisaGui":
        return self

    def __exit__(self, _kind, _value, _traceback) -> None:
        self.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exe", type=Path, default=Path(__file__).parents[1] / "assets" / "ELISACalc.exe")
    parser.add_argument("--probe-paste", action="store_true")
    parser.add_argument("--probe-regress", action="store_true")
    parser.add_argument("--linger", type=float, default=0.0, help="keep the probe window open for inspection")
    args = parser.parse_args()
    with ElisaGui(args.exe) as app:
        result = {"pid": app.process.pid, "main_window": app.main_window, "controls": app.controls()}
        if args.probe_paste or args.probe_regress:
            result["clipboard_matrix"] = app.paste_matrix([(1, 10), (2, 20), (3, 30)])
        if args.probe_regress:
            app.click("回归/拟合(&R)")
            time.sleep(1)
            result["windows_after_regression"] = [
                {
                    "handle": hwnd,
                    "class": class_name(hwnd),
                    "text": window_text(hwnd),
                    "children": child_windows(hwnd),
                }
                for hwnd in top_windows(app.process.pid)
            ]
            app.click("复制(&C)")
            time.sleep(0.5)
            result["copied_text"] = get_clipboard_text()
        print(json.dumps(result, ensure_ascii=False, indent=2))
        if args.linger:
            time.sleep(args.linger)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
