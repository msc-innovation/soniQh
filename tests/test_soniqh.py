"""Automated regression tests for soniQh using synthetic light curves.

Run from the repository root:
    python -m unittest discover -s tests -v

Requires Playwright and its Chromium browser (see requirements.txt).
The browser must be able to load the Plotly dependency used by soniQh.html.
No astronomical archive, DP1 data, or audio recording is required.
"""

import csv
import math
import re
import unittest
from pathlib import Path
from statistics import median

from playwright.sync_api import sync_playwright


TEST_DIR = Path(__file__).resolve().parent
HTML = TEST_DIR.parent / "sourcecode" / "soniQh.html"
FIXTURES = TEST_DIR / "fixtures"
TOL = 1e-7


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def percentile(values, fraction):
    values = sorted(values)
    index = (len(values) - 1) * fraction
    low = math.floor(index)
    high = math.ceil(index)
    return values[low] + (index - low) * (values[high] - values[low])


class TestSoniQh(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not HTML.is_file():
            raise FileNotFoundError(f"Missing soniQh application: {HTML}")
        cls.playwright = sync_playwright().start()
        cls.addClassCleanup(cls.playwright.stop)
        cls.browser = cls.playwright.chromium.launch(headless=True)
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        self.page = self.browser.new_page(accept_downloads=True)
        self.addCleanup(self.page.close)
        self.page.set_default_timeout(30_000)
        self.page.goto(HTML.as_uri())
        self.page.wait_for_function("typeof Plotly !== 'undefined'")

    def load_curve(self, filename, band, instrument, flux=False):
        path = FIXTURES / filename
        self.assertTrue(path.is_file(), f"Missing synthetic fixture: {path}")
        n = self.page.locator(".dataset-row").count()

        if n > 0:
            self.page.locator('[data-workspace-view="explore"]').click()
        self.page.select_option("#filterSelect", band)
        self.page.select_option("#instrumentSelect", instrument)
        self.page.locator("#fluxInput").set_checked(flux)
        self.page.locator("#csvFile").set_input_files(str(path))
        self.page.locator("#addDatasetButton").click()
        self.page.locator(".dataset-row").nth(n).wait_for()
        return read_csv(path)

    def export(self, view, button):
        self.page.locator(f'[data-workspace-view="{view}"]').click()
        with self.page.expect_download() as info:
            self.page.locator(button).click()
        return read_csv(info.value.path())

    def mapping(self, mode):
        self.page.select_option("#mappingMode", mode)
        rows = self.export("analysis", "#downloadMappingAnalysisCsv")
        return {row["filter"]: row for row in rows}

    def measurements(self, band):
        badge = self.page.locator(".filter-badge").filter(
            has_text=re.compile(rf"^{re.escape(band)}$")
        )
        row = self.page.locator(".dataset-row").filter(has=badge)
        self.assertEqual(row.count(), 1, f"Expected one dataset for {band}")
        row.locator(".filter-badge").click()
        self.assertTrue(row.evaluate("el => el.classList.contains('active')"))
        return self.export("data", "#downloadMeasurementCsv")

    def close_point_lab(self):
        if self.page.locator("body").evaluate(
            "el => el.classList.contains('point-lab-open')"
        ):
            self.page.locator("#pointLabClose").click()

    def assert_numeric(self, actual, expected, tol=TOL):
        self.assertAlmostEqual(float(actual), float(expected), delta=tol)

    def assert_input_preserved(self, rows, original, band):
        self.assertEqual(len(rows), len(original))
        for index, (row, source) in enumerate(zip(rows, original), start=1):
            self.assertEqual(int(row["CSV row"]), index)
            self.assertEqual(row["Filter"], band)
            # These are the three headers in the supplied synthetic fixtures.
            self.assertEqual(float(row["mjd"]), float(source["mjd"]))
            self.assertEqual(float(row["Original magnitude"]), float(source["magnitude"]))
            self.assertEqual(float(row["Reported psMagErr"]), float(source["psMagErr"]))

    def assert_pitches(self, rows, expected):
        self.assertEqual(len(rows), len(expected))
        for row, pitch in zip(rows, expected):
            self.assert_numeric(row["Raw MIDI"], pitch)
            self.assertEqual(row["Included in playback"], "Yes")

    def assert_timeline(self, curves):
        # Validate calculated event onsets, not acoustic playback timing.
        self.page.locator('[data-workspace-view="explore"]').click()
        self.page.locator("#timeAmount").fill("1")
        self.page.select_option("#timeUnit", "day")
        origin = min(float(r["mjd"]) for curve in curves.values() for r in curve)
        expected = sorted(
            (band, float(row["mjd"]) - origin)
            for band, curve in curves.items()
            for row in curve
        )
        actual = sorted(
            (event["filter"], event["time"])
            for event in self.page.evaluate("buildPlaybackEvents()")
        )
        self.assertEqual(len(actual), len(expected))
        for (band, onset), (expected_band, expected_onset) in zip(actual, expected):
            self.assertEqual(band, expected_band)
            self.assert_numeric(onset, expected_onset)

    def test_A_baseline_independent_mapping_and_timing(self):
        g = self.load_curve("01_baseline_g_piano.csv", "g", "Piano")
        r = self.load_curve("02_baseline_r_guitar.csv", "r", "Acoustic guitar")
        summary = self.mapping("baseline")
        self.assertEqual(set(summary), {"g", "r"})
        for band, source, pitches in [
            ("g", g, [60, 61, 60, 59, 60]),
            ("r", r, [62, 63, 62, 61, 62]),
        ]:
            with self.subTest(band=band):
                self.assert_numeric(summary[band]["mag_per_semitone"], 0.1)
                rows = self.measurements(band)
                self.assert_input_preserved(rows, source, band)
                self.assert_pitches(rows, pitches)
                for row in rows:
                    self.assert_numeric(row["Sounding MIDI"], row["Raw MIDI"])
        self.assert_timeline({"g": g, "r": r})

    def test_B_fractional_midi_and_detune(self):
        source = self.load_curve("03_detune_g_piano.csv", "g", "Piano")
        summary = self.mapping("baseline")
        self.assert_numeric(summary["g"]["mag_per_semitone"], 0.1)
        rows = self.measurements("g")
        self.assert_input_preserved(rows, source, "g")
        expected = [61.5, 60.5, 60, 59.5, 58.5]
        self.assert_pitches(rows, expected)
        for row, pitch in zip(rows, expected):
            # At a half-semitone boundary floating-point rounding can choose
            # either adjacent note; both must reconstruct the same exact pitch.
            raw = float(row["Raw MIDI"])
            nearest = math.floor(raw + 0.5)
            cents = float(row["Auto detune (cents)"])
            names = ["C", "C♯", "D", "D♯", "E", "F", "F♯", "G", "G♯", "A", "A♯", "B"]
            self.assertEqual(row["Nearest note"],
                             f"{names[nearest % 12]}{nearest // 12 - 1}")
            self.assert_numeric(nearest + cents / 100, pitch)
            self.assert_numeric(row["Mapped frequency (Hz)"],
                                440 * 2 ** ((pitch - 69) / 12))
        self.assert_numeric(abs(float(rows[1]["Auto detune (cents)"])), 50)

    def test_C_full_range_limits(self):
        source = self.load_curve("04_fullrange_g_piano.csv", "g", "Piano")
        summary = self.mapping("full-range")
        self.assert_numeric(summary["g"]["mag_per_semitone"], 4 / 87)
        self.assertEqual(int(summary["g"]["percussion_count"]), 0)
        rows = self.measurements("g")
        self.assert_input_preserved(rows, source, "g")
        self.assert_pitches(rows, [108, 86.25, 75.375, 64.5, 21])
        for row in rows:
            self.assertEqual(row["Actual sound type"], "Sampled instrument")
            self.assert_numeric(row["Sounding MIDI"], row["Raw MIDI"])

    def test_D_shared_register_fit(self):
        g = self.load_curve("05_shared_g_piano.csv", "g", "Piano")
        r = self.load_curve("06_shared_r_guitar.csv", "r", "Acoustic guitar")
        summary = self.mapping("shared-orchestra")
        self.assertEqual(set(summary), {"g", "r"})
        step = float(summary["g"]["mag_per_semitone"])
        self.assertGreater(step, 0)
        self.assert_numeric(summary["r"]["mag_per_semitone"], step)
        center = median(float(row["magnitude"]) for row in g + r)
        for band, source, low, high in [("g", g, 21, 108), ("r", r, 40, 84)]:
            with self.subTest(band=band):
                rows = self.measurements(band)
                self.assert_input_preserved(rows, source, band)
                values = [float(row["magnitude"]) for row in source]
                self.assert_pitches(rows, [72 - (y - center) / step for y in values])
                shift = float(summary[band]["sounding_octave_shift"])
                self.assert_numeric(shift, round(shift))
                for row in rows:
                    self.assert_numeric(row["Octave shift"], shift)
                    self.assert_numeric(row["Sounding MIDI"],
                                        float(row["Raw MIDI"]) + 12 * shift)
                for fraction, key in [(0.05, "p5_mag"), (0.95, "p95_mag")]:
                    y = percentile(values, fraction)
                    self.assert_numeric(summary[band][key], y)
                    pitch = 72 - (y - center) / step + 12 * shift
                    self.assertGreaterEqual(pitch, low - TOL)
                    self.assertLessEqual(pitch, high + TOL)
        self.assert_timeline({"g": g, "r": r})

    def test_E_constant_curve_fallback(self):
        source = self.load_curve("07_edge_constant_g.csv", "g", "Piano")
        summary = self.mapping("baseline")
        self.assert_numeric(summary["g"]["mag_per_semitone"], 0.01)
        rows = self.measurements("g")
        self.assert_input_preserved(rows, source, "g")
        self.assert_pitches(rows, [60] * 3)
        self.mapping("full-range")
        rows = self.measurements("g")
        self.assert_input_preserved(rows, source, "g")
        self.assert_pitches(rows, [64.5] * 3)

    def test_F_tiny_magnitude_spacing(self):
        source = self.load_curve("08_edge_tiny_spacing_g.csv", "g", "Piano")
        summary = self.mapping("baseline")
        self.assert_numeric(summary["g"]["mag_per_semitone"], 0.01)
        rows = self.measurements("g")
        self.assert_input_preserved(rows, source, "g")
        self.assert_pitches(rows, [60, 60, 59])
        self.assertNotEqual(float(rows[0]["Original magnitude"]),
                            float(rows[1]["Original magnitude"]))

    def test_G_flux_mapping_direction(self):
        source = self.load_curve("09_flux_g_piano.csv", "g", "Piano", flux=True)
        summary = self.mapping("baseline")
        self.assert_numeric(summary["g"]["mag_per_semitone"], 2)
        rows = self.measurements("g")
        self.assert_input_preserved(rows, source, "g")
        self.assert_pitches(rows, [59, 59.5, 60, 60.5, 61])

    def test_H_exclude_and_restore_preserves_original_rows(self):
        source = self.load_curve("04_fullrange_g_piano.csv", "g", "Piano")
        self.mapping("full-range")
        before = self.measurements("g")
        self.page.locator('[data-workspace-view="explore"]').click()
        dataset_id = self.page.locator(".dataset-row").get_attribute("data-id")
        self.page.evaluate("id => selectMeasurement(id, 0)", dataset_id)
        toggle = self.page.locator("#toggleSelectedPoint")
        self.assertEqual(toggle.inner_text().strip(), "Exclude selected")
        toggle.click()
        self.close_point_lab()
        summary = self.mapping("full-range")
        self.assertEqual(int(summary["g"]["total_count"]), 5)
        self.assertEqual(int(summary["g"]["included_count"]), 4)
        self.assert_numeric(summary["g"]["mag_per_semitone"], 3 / 87)
        after = self.measurements("g")
        self.assert_input_preserved(after, source, "g")
        self.assertEqual([row["Included in playback"] for row in after],
                         ["No", "Yes", "Yes", "Yes", "Yes"])
        events = self.page.evaluate("buildPlaybackEvents()")
        self.assertEqual(sorted(event["pointIndex"] for event in events), [1, 2, 3, 4])
        self.page.locator('[data-workspace-view="explore"]').click()
        self.page.evaluate("id => selectMeasurement(id, 0)", dataset_id)
        self.assertEqual(toggle.inner_text().strip(), "Restore selected")
        toggle.click()
        self.close_point_lab()
        summary = self.mapping("full-range")
        self.assertEqual(int(summary["g"]["included_count"]), 5)
        self.assert_numeric(summary["g"]["mag_per_semitone"], 4 / 87)
        restored = self.measurements("g")
        self.assert_input_preserved(restored, source, "g")
        self.assert_pitches(restored, [float(row["Raw MIDI"]) for row in before])


if __name__ == "__main__":
    unittest.main(verbosity=2)
