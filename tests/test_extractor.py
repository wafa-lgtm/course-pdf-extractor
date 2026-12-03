"""Unit tests for the course-pdf-extractor tool."""

from __future__ import annotations

import unittest
from pathlib import Path

from extractor import (
    DEFAULT_URL,
    build_item_stem,
    parse_args,
    with_retries,
)


class TestBuildItemStem(unittest.TestCase):
    """Tests for tutorial/material filename stem generation."""

    def test_standard_tutorial_titles(self) -> None:
        self.assertEqual(
            build_item_stem("Tutorial 1 – Introduction and History of HCI", "Tuto1.html", 1),
            "Tutorial_01",
        )
        self.assertEqual(
            build_item_stem("Tutorial 4 – Mockups", "Tuto4.html", 4),
            "Tutorial_04",
        )

    def test_sub_tutorial_titles(self) -> None:
        self.assertEqual(
            build_item_stem("Tutorial 5.1 – Bastien and Scapin Criteria", "Tuto5_1.html", 5),
            "Tutorial_05_1",
        )
        self.assertEqual(
            build_item_stem("Tutorial 5.2 – Usability Testing", "Tuto5_2.html", 6),
            "Tutorial_05_2",
        )

    def test_url_fallback(self) -> None:
        self.assertEqual(build_item_stem("Item 2", "https://example.com/Tuto2.html", 2), "Tutorial_02")

    def test_generic_title_slug(self) -> None:
        self.assertEqual(build_item_stem("Lecture 1: Overview", "https://example.com/lec1.html", 1), "Lecture_1_Overview")


class TestWithRetries(unittest.TestCase):
    """Tests for retry helper."""

    def test_retries_then_succeeds(self) -> None:
        attempts = {"count": 0}

        def flaky() -> str:
            attempts["count"] += 1
            if attempts["count"] < 2:
                raise OSError("temporary glitch")
            return "ok"

        result = with_retries(flaky, retries=3, description="flaky test", base_delay=0.01)
        self.assertEqual(result, "ok")
        self.assertEqual(attempts["count"], 2)

    def test_exhausts_retries(self) -> None:
        def always_fail() -> str:
            raise OSError("network down")

        with self.assertRaises(RuntimeError):
            with_retries(always_fail, retries=2, description="always fail", base_delay=0.01)


class TestParseArgs(unittest.TestCase):
    """Tests for CLI argument parsing."""

    def test_defaults(self) -> None:
        args = parse_args([])
        self.assertEqual(args.url, DEFAULT_URL)
        self.assertEqual(args.specialty, "L3 ISIL")
        self.assertEqual(args.module, "HCI")
        self.assertEqual(args.material, "Tutorials")
        self.assertEqual(args.output_dir, Path("HCI_Tutorials"))
        self.assertFalse(args.skip_solutions)

    def test_custom_args(self) -> None:
        args = parse_args([
            "--url", "https://example.com/",
            "--specialty", "M2 ASD",
            "--module", "Algo",
            "--material", "Labs",
            "--output-dir", "Out",
            "--skip-solutions",
            "--headed",
        ])
        self.assertEqual(args.url, "https://example.com/")
        self.assertEqual(args.specialty, "M2 ASD")
        self.assertEqual(args.output_dir, Path("Out"))
        self.assertTrue(args.skip_solutions)
        self.assertTrue(args.headed)


if __name__ == "__main__":
    unittest.main()
