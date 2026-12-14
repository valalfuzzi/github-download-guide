"""Offline tests: no network, no Firecrawl. Images are drawn on the spot."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import download_guide as dg  # noqa: E402


def color_near(px, rgb, tol=40):
    return all(abs(a - b) <= tol for a, b in zip(px, rgb))


class PickAssetsTest(unittest.TestCase):
    def test_prefers_universal_dmg_and_x64_msi(self):
        picked = dg.pick_assets(dg.DEMO_ASSETS)
        self.assertEqual(picked["mac"], "example-app_1.4.0_universal.dmg")
        self.assertEqual(picked["win"], "example-app_1.4.0_x64_en-US.msi")

    def test_apple_silicon_dmg_when_no_universal(self):
        picked = dg.pick_assets(["tool_x64.dmg", "tool_aarch64.dmg"])
        self.assertEqual(picked["mac"], "tool_aarch64.dmg")

    def test_x64_exe_beats_arm_and_32_bit(self):
        picked = dg.pick_assets(["tool-arm64-setup.exe", "tool-x86-setup.exe",
                                 "tool-x64-setup.exe"])
        self.assertEqual(picked["win"], "tool-x64-setup.exe")

    def test_plain_exe_beats_arm(self):
        picked = dg.pick_assets(["Tool-arm64.exe", "Tool-Setup.exe"])
        self.assertEqual(picked["win"], "Tool-Setup.exe")

    def test_skips_portable_builds(self):
        picked = dg.pick_assets(["tool-portable.exe", "tool.zip"])
        self.assertIsNone(picked["win"])

    def test_nothing_to_install(self):
        picked = dg.pick_assets(["tool.AppImage", "tool.deb", "tool.tar.gz",
                                 "Source code (zip)"])
        self.assertEqual(picked, {"mac": None, "win": None})

    def test_extension_is_case_insensitive(self):
        picked = dg.pick_assets(["Tool.DMG", "Tool.MSI"])
        self.assertEqual(picked, {"mac": "Tool.DMG", "win": "Tool.MSI"})

    def test_source_rows(self):
        self.assertEqual(dg.source_rows(dg.DEMO_ASSETS),
                         ["Source code (zip)", "Source code (tar.gz)"])


class RepoLinkTest(unittest.TestCase):
    def test_parses_owner_and_repo(self):
        self.assertEqual(dg.parse_repo("https://github.com/someone/some-app.git"),
                         ("someone", "some-app"))
        self.assertEqual(dg.parse_repo("github.com/someone/some-app/releases?x=1"),
                         ("someone", "some-app"))

    def test_rejects_other_links(self):
        with self.assertRaises(ValueError):
            dg.parse_repo("https://example.com/some-app")


class LabelsTest(unittest.TestCase):
    def test_both_languages_have_the_same_keys(self):
        self.assertEqual(set(dg.LABELS["en"]), set(dg.LABELS["es"]))
        self.assertEqual(set(dg.NOT_APPLICABLE), set(dg.LABELS))

    def test_label_text(self):
        self.assertEqual(dg.LABELS["en"]["mac"], "Have a Mac? This one")
        self.assertEqual(dg.LABELS["en"]["win"], "Have Windows? This one")
        self.assertEqual(dg.LABELS["es"]["mac"], "¿Tienes Mac? Este")
        self.assertEqual(dg.LABELS["es"]["win"], "¿Tienes Windows? Este")

    def test_spanish_uses_tu(self):
        text = " ".join(dg.LABELS["es"].values()) + dg.NOT_APPLICABLE["es"]
        for word in ("vos", "tenés", "vosotros"):
            self.assertNotIn(word, text.lower())


class GeometryTest(unittest.TestCase):
    def rows(self, names):
        return [{"name": n, "x": 0, "y": i * 10, "w": 100, "h": 10} for i, n in enumerate(names)]

    def test_closeup_merges_nearby_rows(self):
        rows = self.rows(list("abcdef"))
        self.assertEqual(dg.closeup_segments(rows, ["b", "d"]), [(0, 4)])

    def test_closeup_splits_far_rows(self):
        rows = self.rows(list("abcdefghij"))
        self.assertEqual(dg.closeup_segments(rows, ["a", "j"]), [(0, 1), (8, 9)])

    def test_struck_runs_longest_first(self):
        rows = self.rows(list("abcdefg"))
        self.assertEqual(dg.struck_runs(rows, {"b", "d"}), [(4, 6), (0, 0), (2, 2)])


class DrawingTest(unittest.TestCase):
    def setUp(self):
        self.labels = dg.LABELS["en"]
        self.picked = dg.pick_assets(dg.DEMO_ASSETS)

    def test_code_button_is_crossed_and_releases_boxed(self):
        img, pos = dg.fake_repo_page()
        out = dg.draw_repo_page(img, pos, self.labels)
        c, r = pos["code"], pos["releases"]
        center = (c["x"] + c["w"] // 2, c["y"] + c["h"] // 2)
        self.assertTrue(color_near(out.getpixel(center), dg.PALETTE["no"]))
        edge = (r["x"] - 9, r["y"] + r["h"] // 2)  # inside the 8 px box line
        self.assertTrue(color_near(out.getpixel(edge), dg.PALETTE["yes"]))
        self.assertEqual(out.size, img.size)

    def test_release_page_keeps_installers_and_fades_the_rest(self):
        img, rows = dg.fake_release_page()
        out = dg.draw_release_page(img, rows, self.picked, self.labels)
        self.assertGreater(out.width, img.width)  # room was added for labels
        by_name = {r["name"]: r for r in rows}
        mac = by_name[self.picked["mac"]]
        self.assertTrue(color_near(out.getpixel((mac["x"] - 3, mac["y"] + mac["h"] // 2)),
                                   dg.PALETTE["yes"]))
        deb = by_name["example-app_1.4.0_amd64.deb"]
        faded = out.getpixel((deb["x"] + deb["w"] - 20, deb["y"] + deb["h"] // 2))
        self.assertTrue(color_near(faded, dg.PALETTE["paper"], tol=20))
        strike = out.getpixel((deb["x"] + 60, deb["y"] + deb["h"] // 2))
        self.assertTrue(color_near(strike, dg.PALETTE["no"]))

    def test_closeup_zooms_two_segments(self):
        img, rows = dg.fake_release_page()
        out = dg.draw_closeup(img, rows, self.picked, self.labels)
        segs = dg.closeup_segments(rows, [self.picked["mac"], self.picked["win"]])
        self.assertEqual(len(segs), 2)
        expected = sum((hi - lo + 1) * 44 * 2 for lo, hi in segs) + 50 + 40 * 2 + 10
        self.assertEqual(out.height, expected)

    def test_works_with_only_a_mac_installer(self):
        names = ["only.dmg", "only.deb", "Source code (zip)"]
        img, rows = dg.fake_release_page(names)
        picked = dg.pick_assets(names)
        dg.draw_release_page(img, rows, picked, self.labels)
        dg.draw_closeup(img, rows, picked, self.labels)


class NotApplicableTest(unittest.TestCase):
    def test_stops_before_screenshots_when_no_installers(self):
        original = dg.release_assets
        dg.release_assets = lambda owner, repo: ["tool.deb", "Source code (zip)"]
        try:
            with self.assertRaises(dg.NotApplicable):
                dg.build("https://github.com/someone/tool", Path("/nonexistent"), "en")
        finally:
            dg.release_assets = original


if __name__ == "__main__":
    unittest.main()


class SpreadTests(unittest.TestCase):
    def test_close_labels_are_pushed_apart_in_order(self):
        tops = dg.spread([700, 744, 300], min_gap=76)
        self.assertEqual(tops[2], 300)
        self.assertGreaterEqual(tops[1] - tops[0], 75)
        self.assertLess(tops[0], 700)
        self.assertGreater(tops[1], 744)

    def test_far_labels_stay_put(self):
        self.assertEqual(dg.spread([100, 300, 500]), [100, 300, 500])
