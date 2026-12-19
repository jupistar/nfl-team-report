"""Offline release tests using real image encoders and isolated directories."""
from pathlib import Path
import tempfile
import unittest

from PIL import Image
from PIL.PngImagePlugin import PngInfo

from publishing.release import check, prepare, stage


def render(iSeason, iWeek, issue, sColor="navy", iFrames=None):
    info = PngInfo()
    info.add_text("Title", f"Actual vs. expected ANY/A | {iSeason} Week {iWeek}")
    with Image.new("RGB", (2400, 2820), sColor) as chart:
        chart.save(issue / "anya.png", pnginfo=info)
    iFrames = iFrames or iWeek
    lst_frames = [Image.new("RGB", (1200, 1410), (i, 48, 96)) for i in range(iFrames)]
    lst_frames[0].save(issue / "anya.gif", save_all=True, append_images=lst_frames[1:],
                       duration=[2000] * (iFrames - 1) + [4000], loop=0)


def files(folder):
    return {p.relative_to(folder): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


class Publication(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent)
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / "staging"
        self.site = Path(tmp.name) / "site"
        self.site.mkdir()
        self.public = self.site / "public"

    def test_preview_and_repeat(self):
        sID = stage(2026, 2, self.folder, render)
        self.assertRegex(sID, r"^[0-9a-f]{16}$")
        issue = self.folder / "2026" / "w02" / sID / "qb" / "2026" / "w02"
        sPage = (issue / "index.html").read_text(encoding="utf-8")
        self.assertIn('href="anya.gif"', sPage)
        self.assertIn('src="anya.png"', sPage)
        self.assertNotIn('src="anya.gif"', sPage)
        self.assertFalse(self.public.exists())
        prepare(2026, 2, sID, self.folder, self.site)
        dctFirst = files(self.public)
        self.assertEqual(stage(2026, 2, self.folder, render), sID)
        prepare(2026, 2, sID, self.folder, self.site)
        self.assertEqual(files(self.public), dctFirst)
        self.assertEqual(check(self.public), [(2026, 2)])

    def test_failed_render_preserves_previous_stage(self):
        def interrupted(iSeason, iWeek, issue):
            (issue / "anya.png").write_bytes(b"partial")
            raise RuntimeError("interrupted")

        stage(2026, 2, self.folder, render)
        dctFirst = files(self.folder)
        with self.assertRaises(RuntimeError):
            stage(2026, 2, self.folder, interrupted)
        self.assertEqual(files(self.folder), dctFirst)

    def test_bad_render_is_never_staged(self):
        def broken(iSeason, iWeek, issue):
            render(iSeason, iWeek, issue)
            (issue / sFile).write_bytes(b"damaged")

        for sFile in ("anya.png", "anya.gif"):
            with self.subTest(sFile=sFile), self.assertRaises(ValueError):
                stage(2026, 2, self.folder, broken)
            self.assertFalse(files(self.folder))

    def test_valid_images_for_the_wrong_cutoff(self):
        def stale_chart(iSeason, iWeek, issue):
            render(iSeason, iWeek - 1, issue, iFrames=iWeek)

        def short_animation(iSeason, iWeek, issue):
            render(iSeason, iWeek, issue, iFrames=iWeek - 1)

        for fnRender in (stale_chart, short_animation):
            with self.subTest(fnRender=fnRender.__name__), self.assertRaises(ValueError):
                stage(2026, 3, self.folder, fnRender)
            self.assertFalse(files(self.folder))

    def test_staged_page_changed_after_review(self):
        sID = stage(2026, 2, self.folder, render)
        page = self.folder / "2026" / "w02" / sID / "qb" / "2026" / "w02" / "index.html"
        page.write_text("edited", encoding="utf-8")
        with self.assertRaises(ValueError):
            prepare(2026, 2, sID, self.folder, self.site)
        self.assertFalse(files(self.public))

    def test_same_week_different_edition_cannot_replace_archive(self):
        def revised(iSeason, iWeek, issue):
            render(iSeason, iWeek, issue, "teal")

        sFirst = stage(2026, 2, self.folder, render)
        prepare(2026, 2, sFirst, self.folder, self.site)
        dctFirst = files(self.public)
        sNext = stage(2026, 2, self.folder, revised)
        self.assertNotEqual(sFirst, sNext)
        with self.assertRaises(ValueError):
            prepare(2026, 2, sNext, self.folder, self.site)
        self.assertEqual(files(self.public), dctFirst)

    def test_archive_rejects_extra_and_missing_files(self):
        sID = stage(2026, 2, self.folder, render)
        prepare(2026, 2, sID, self.folder, self.site)
        extra = self.public / "games.csv"
        extra.write_text("private", encoding="utf-8")
        with self.assertRaises(ValueError):
            check(self.public)
        extra.unlink()
        (self.public / "qb" / "2026" / "w02" / "anya.png").unlink()
        with self.assertRaises(ValueError):
            check(self.public)

    def test_backfill_keeps_newest_chart_on_index(self):
        for iWeek in (3, 2):
            sID = stage(2026, iWeek, self.folder, render)
            prepare(2026, iWeek, sID, self.folder, self.site)
        self.assertCountEqual(check(self.public), [(2026, 2), (2026, 3)])
        sPage = (self.public / "qb" / "index.html").read_text(encoding="utf-8")
        self.assertIn('src="2026/w03/anya.png"', sPage)
        self.assertIn('href="2026/w02/', sPage)
        self.assertNotIn('src="2026/w03/anya.gif"', sPage)


    def test_release_lock_leaves_both_editions_alone(self):
        sID = stage(2026, 2, self.folder, render)
        lock = self.site / ".prepare.lock"
        lock.touch()
        with self.assertRaises(ValueError):
            prepare(2026, 2, sID, self.folder, self.site)
        self.assertTrue(lock.exists())
        self.assertFalse(self.public.exists())

    def test_failed_install_restores_previous_site(self):
        from unittest.mock import patch

        sFirst = stage(2026, 2, self.folder, render)
        sNext = stage(2026, 3, self.folder, render)
        prepare(2026, 2, sFirst, self.folder, self.site)
        dctFirst = files(self.public)
        fnRename = Path.rename

        def interrupt(path, target):
            if path.name == "site" and target == self.public:
                raise PermissionError("Blocked directory swap")
            return fnRename(path, target)

        with patch.object(Path, "rename", interrupt), self.assertRaises(PermissionError):
            prepare(2026, 3, sNext, self.folder, self.site)
        self.assertEqual(files(self.public), dctFirst)
        self.assertFalse((self.site / ".prepare.lock").exists())
        self.assertFalse((self.site / ".previous-public").exists())

    def test_template_update_requires_explicit_rebuild_and_preserves_media(self):
        sID = stage(2026, 2, self.folder, render)
        prepare(2026, 2, sID, self.folder, self.site)
        dctFirst = files(self.public)
        (self.public / "charts.css").write_text("/* older format */", encoding="utf-8")
        (self.public / "qb/2026/w02/index.html").write_text("older page", encoding="utf-8")
        with self.assertRaises(ValueError):
            prepare(2026, 2, sID, self.folder, self.site)
        prepare(2026, 2, sID, self.folder, self.site, fRebuild=True)
        self.assertEqual(files(self.public), dctFirst)


    def test_hosting_uses_the_report_checkout(self):
        import json
        from common.nfl_common import ROOT
        from publishing.__main__ import PREVIEWS, SITE_DIR

        self.assertEqual(SITE_DIR, ROOT / "site")
        self.assertFalse((SITE_DIR / ".git").exists())
        self.assertNotIn(ROOT, PREVIEWS.resolve().parents)
        config = json.loads((SITE_DIR / "wrangler.jsonc").read_text(encoding="utf-8-sig"))
        self.assertEqual((SITE_DIR / config["assets"]["directory"]).resolve(), SITE_DIR / "public")

    def test_prepare_never_uses_a_nested_checkout(self):
        from argparse import Namespace
        from unittest.mock import patch
        from publishing import __main__ as cli

        sID = stage(2026, 2, self.folder, render)
        (self.site / "wrangler.jsonc").write_bytes((cli.SITE_DIR / "wrangler.jsonc").read_bytes())
        args = Namespace(action="prepare", season=2026, through=2, preview=sID, rebuild_pages=False)
        with patch.object(cli, "SITE_DIR", self.site), patch.object(cli, "PREVIEWS", self.folder):
            cli.run(args)
            self.assertEqual(check(self.public), [(2026, 2)])
            (self.site / ".git").mkdir()
            with self.assertRaises(ValueError):
                cli.run(args)
