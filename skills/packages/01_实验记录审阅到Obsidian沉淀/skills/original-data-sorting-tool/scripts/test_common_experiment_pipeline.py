#!/usr/bin/env python3
"""Behavior tests for physical-sample numbering and application scheduling."""

from __future__ import annotations

import unittest
from datetime import date, datetime, timedelta

from common_experiment_pipeline import (
    apply_header_metadata,
    assign_physical_sample_numbers,
    assert_schedule_output_order,
    audit_application_schedule,
    audit_schedule_output_order,
    logical_sort_records,
    mark_uniformity_records,
    normalize_batch_identity,
    normalize_sample_identity,
    schedule_anticoagulant_records,
    schedule_application_batches,
    build_calibration_time_map,
    select_curve_date,
)
from process_nt_bnp_raw import parse_curve_date_overrides, schedule as schedule_nt_bnp


def record(sample: str, repeat: int, **extra: object) -> dict[str, object]:
    return {
        "sample_id": sample,
        "batch_label": "批次1",
        "context": "0h",
        "repeat_index": repeat,
        "source_sheet": "试验原表",
        "source_row": repeat,
        **extra,
    }


class CommonScheduleTests(unittest.TestCase):
    def test_project_curve_date_override_preserves_exact_time(self) -> None:
        overrides = parse_curve_date_overrides(
            ["2025-06-16=2025-06-28 07:49:46"]
        )
        self.assertEqual(
            overrides[date(2025, 6, 16)],
            datetime(2025, 6, 28, 7, 49, 46),
        )
        date_only = parse_curve_date_overrides(["2024-10-01=2025-06-24"])
        self.assertEqual(date_only[date(2024, 10, 1)], datetime(2025, 6, 24))

    def test_batch_and_qc_aliases_share_identity(self) -> None:
        self.assertEqual(normalize_batch_identity("批次1"), normalize_batch_identity("批次一"))
        self.assertEqual(
            normalize_batch_identity("批次一：P250606"),
            normalize_batch_identity("批次1"),
        )
        self.assertEqual(normalize_sample_identity("QC1"), normalize_sample_identity("质控品QC1"))
        aliases = [
            record("QC1", 1, batch_label="批次1"),
            record("质控品QC1", 2, batch_label="批次一"),
        ]
        assign_physical_sample_numbers(aliases)
        self.assertEqual({row["number"] for row in aliases}, {1})

    def test_logical_sort_uses_date_batch_timepoint_sample_and_repeat(self) -> None:
        rows = [
            record("S1", 1, detection_date=date(2026, 8, 20), batch_label="批次1", context="0h"),
            record("S1", 1, detection_date=date(2026, 8, 19), batch_label="批次二", context="0h"),
            record("S1", 2, detection_date=date(2026, 8, 19), batch_label="批次一", context="3h"),
            record("S2", 1, detection_date=date(2026, 8, 19), batch_label="批次1", context="1h"),
            record("S1", 1, detection_date=date(2026, 8, 19), batch_label="批次1", context="3h"),
        ]
        logical_sort_records(rows)
        self.assertEqual(
            [(row["detection_date"], row["batch_label"], row["context"], row["sample_id"], row["repeat_index"]) for row in rows],
            [
                (date(2026, 8, 19), "批次1", "1h", "S2", 1),
                (date(2026, 8, 19), "批次1", "3h", "S1", 1),
                (date(2026, 8, 19), "批次一", "3h", "S1", 2),
                (date(2026, 8, 19), "批次二", "0h", "S1", 1),
                (date(2026, 8, 20), "批次1", "0h", "S1", 1),
            ],
        )

    def test_normal_repeats_share_number_and_application_capacity(self) -> None:
        rows = (
            [record("B0", index) for index in range(1, 21)]
            + [record("Q1", index) for index in range(1, 11)]
            + [record("Q2", index) for index in range(1, 11)]
        )
        assign_physical_sample_numbers(rows)
        self.assertEqual({row["number"] for row in rows[:20]}, {1})
        self.assertEqual({row["number"] for row in rows[20:30]}, {2})
        self.assertEqual({row["number"] for row in rows[30:]}, {3})

        start = datetime(2026, 8, 19, 8, 0, 0)
        schedule_application_batches(rows, start, instrument_model="i2910", random_seed="ordinary")
        self.assertEqual({row["application_batch_id"] for row in rows}, {"application-001"})
        self.assertEqual({row["application_physical_sample_count"] for row in rows}, {3})
        first_application = rows[0]["application_time"]
        self.assertNotEqual(first_application.second, 0)
        self.assertEqual({row["application_time"] for row in rows[:20]}, {first_application})
        self.assertEqual(
            {row["application_time"] for row in rows[20:]},
            {first_application + timedelta(seconds=10)},
        )
        self.assertEqual(audit_application_schedule(rows)["status"], "passed")

    def test_uniformity_tests_are_independent_and_split_by_boundary(self) -> None:
        rows = [
            record(
                "B" if index <= 45 else "C",
                index,
                source_cell=f"B{index}",
                level="B" if index <= 45 else "C",
            )
            for index in range(1, 91)
        ]
        mark_uniformity_records(rows, application_boundary_key="level")
        assign_physical_sample_numbers(rows)
        self.assertEqual(len({row["number"] for row in rows}), 90)

        schedule_application_batches(
            rows,
            datetime(2026, 8, 19, 9, 0, 0),
            instrument_model="i2910",
            random_seed="uniformity",
        )
        batches = [row["application_batch_id"] for row in rows]
        self.assertEqual(batches.count("application-001"), 45)
        self.assertEqual(batches.count("application-002"), 45)
        gap = (rows[45]["application_time"] - rows[44]["completion_time"]).total_seconds()
        self.assertGreaterEqual(gap, 300)
        self.assertLessEqual(gap, 600)
        self.assertEqual(audit_application_schedule(rows)["status"], "passed")

    def test_i1910_uses_30_second_cadence_without_inferred_i2910_capacity(self) -> None:
        rows = [record(f"S{index}", 1) for index in range(1, 71)]
        assign_physical_sample_numbers(rows)
        schedule_application_batches(
            rows,
            datetime(2026, 8, 19, 10, 0, 0),
            instrument_model="i1910",
            random_seed="i1910",
        )
        self.assertEqual({row["application_batch_id"] for row in rows}, {"application-001"})
        self.assertEqual(
            (rows[1]["completion_time"] - rows[0]["completion_time"]).total_seconds(),
            30,
        )

    def test_schedule_is_reproducible(self) -> None:
        left = [record(f"S{index}", 1) for index in range(1, 62)]
        right = [dict(row) for row in left]
        for rows in (left, right):
            assign_physical_sample_numbers(rows)
            schedule_application_batches(
                rows,
                datetime(2026, 8, 19, 11, 0, 0),
                instrument_model="i2910",
                random_seed="same-seed",
            )
        self.assertEqual(
            [(row["application_time"], row["completion_time"]) for row in left],
            [(row["application_time"], row["completion_time"]) for row in right],
        )

    def test_anticoagulant_rounds_follow_type_blocks_and_capacity(self) -> None:
        rows = [
            record("QC1", 1, context="质控", is_qc=True),
            record("QC2", 1, context="质控", is_qc=True),
        ]
        rows += [record(f"OO{index}", 1, context="OO") for index in range(1, 51)]
        rows += [record(f"P{index}", 1, context="P") for index in range(1, 51)]
        schedule_anticoagulant_records(
            rows,
            datetime(2026, 8, 19, 8, 0, 0),
            random_seed="anticoagulant-reviewed",
        )
        batches: dict[str, set[str]] = {}
        for row in rows:
            batches.setdefault(str(row["application_batch_id"]), set()).add(
                str(row["physical_sample_key"])
            )
        self.assertEqual([len(keys) for keys in batches.values()], [52, 50])
        self.assertEqual(audit_application_schedule(rows)["application_batch_count"], 2)
        first_round = [row for row in rows if row["application_batch_id"].endswith("001")]
        second_round = [row for row in rows if row["application_batch_id"].endswith("002")]
        self.assertEqual(first_round[0]["number"], 1)
        self.assertEqual(second_round[0]["number"], 1)

    def test_curve_age_over_28_days_requires_explicit_confirmation(self) -> None:
        curves = {("P1", "2025-01-01"): [(1.0, 2.0)]}
        detection = datetime(2025, 2, 1, 8, 0, 0)
        with self.assertRaisesRegex(ValueError, "需要用户澄清"):
            select_curve_date(curves, "P1", detection)
        self.assertEqual(
            select_curve_date(curves, "P1", detection, allow_age_overrun=True),
            "2025-01-01",
        )

    def test_calibration_time_has_stable_seconds(self) -> None:
        first = build_calibration_time_map(["2025-06-28"])
        second = build_calibration_time_map(["2025-06-28"])
        self.assertEqual(first, second)
        self.assertNotEqual(first["2025-06-28"].second, 0)

    def test_output_order_audit_blocks_time_regression(self) -> None:
        rows = [record("S1", 1), record("S2", 1)]
        assign_physical_sample_numbers(rows)
        schedule_application_batches(rows, datetime(2026, 8, 19, 8, 0, 0))
        self.assertEqual(audit_schedule_output_order(rows)["status"], "passed")
        rows.reverse()
        self.assertEqual(audit_schedule_output_order(rows)["status"], "blocked")
        with self.assertRaises(ValueError):
            assert_schedule_output_order(rows)

    def test_nt_bnp_qc_starts_after_calibration_finishes(self) -> None:
        event_date = date(2026, 8, 19)
        events = {
            "BNP校准品质控品使用稳定性": {
                "date": event_date,
                "start": datetime(2026, 8, 19, 8, 0, 0),
                "end": datetime(2026, 8, 19, 12, 0, 0),
            }
        }
        calibration = {
            "kind": "calibration", "project": "BNP校准品使用稳定性",
            "timepoint": "0h", "batch": "批次一", "sample": "校准品B",
            "section": "短期稳定性", "source_row": 1,
        }
        quality_control = {
            "kind": "qc", "project": "BNP质控品使用稳定性",
            "timepoint": "0h", "batch": "批次1", "sample": "QC1",
            "section": "短期稳定性", "source_row": 2,
        }
        rows = [quality_control, calibration]
        schedule_nt_bnp(rows, events)
        gap = (
            quality_control["application_time"] - calibration["completion_time"]
        ).total_seconds()
        self.assertGreaterEqual(gap, 300)
        self.assertLessEqual(gap, 600)
        self.assertLess(calibration["schedule_output_order"], quality_control["schedule_output_order"])

    def test_header_metadata_propagates_and_conflicts_block(self) -> None:
        rows = [record("B0", 1), record("B0", 2)]
        apply_header_metadata(
            rows,
            {"project": "KL-6", "unit": "U/mL", "reagent_lot": "P260801"},
            {"project": "B2", "unit": "B3", "reagent_lot": "B4"},
        )
        self.assertTrue(all(row["project"] == "KL-6" for row in rows))
        self.assertEqual(rows[0]["header_metadata_sources"]["reagent_lot"], "B4")
        rows[1]["unit"] = "pg/mL"
        with self.assertRaises(ValueError):
            apply_header_metadata(rows, {"unit": "U/mL"})


if __name__ == "__main__":
    unittest.main()
