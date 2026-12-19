"""Build immutable previews and prepare approved editions in site/public."""
from hashlib import sha256
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory

from PIL import Image

from .pages import CSS, index_page, week_page


HEADERS = """/*
  X-Content-Type-Options: nosniff
  X-Frame-Options: DENY
  Referrer-Policy: strict-origin-when-cross-origin
  Content-Security-Policy: default-src 'none'; img-src 'self'; style-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'

/qb/:year/:week/anya.png
  Cache-Control: public, max-age=31536000, immutable

/qb/:year/:week/anya.gif
  Cache-Control: public, max-age=31536000, immutable
"""


def _key(iSeason, iWeek):
    if not 1000 <= iSeason <= 9999 or not 2 <= iWeek <= 18:
        raise ValueError("Expected a four-digit season and a cutoff from 2 to 18.")
    return Path(str(iSeason), f"w{iWeek:02d}")


def _link(path):
    return path.is_symlink() or (hasattr(path, "is_junction") and path.is_junction())


def _exact(folder, hs_names):
    if not folder.is_dir() or _link(folder):
        raise ValueError(f"Expected a directory at {folder}")
    hs_found = set()
    for path in folder.iterdir():
        if _link(path):
            raise ValueError(f"Unexpected link in publication tree: {path}")
        hs_found.add(path.name)
    if hs_found != hs_names:
        raise ValueError(f"Missing or unexpected entries in {folder}: {sorted(hs_found ^ hs_names)}")


def _media(issue, iSeason, iWeek):
    try:
        with Image.open(issue / "anya.png") as png:
            sTitle = f"Actual vs. expected ANY/A | {iSeason} Week {iWeek}"
            if (png.format != "PNG" or png.size != (2400, 2820)
                    or png.info.get("Title") != sTitle):
                raise ValueError(f"Unexpected chart or cutoff in {issue}")
            png.load()
        with Image.open(issue / "anya.gif") as gif:
            if (gif.format != "GIF" or gif.size != (1200, 1410)
                    or gif.n_frames != iWeek or gif.info.get("loop") != 0):
                raise ValueError(f"Invalid animation in {issue}")
            for idx in range(iWeek):
                gif.seek(idx)
                gif.load()
                if gif.info.get("duration") != (4000 if idx == iWeek - 1 else 2000):
                    raise ValueError(f"Incorrect delay at frame {idx + 1} in {issue}")
    except (OSError, EOFError, SyntaxError) as err:
        raise ValueError(f"Unreadable chart in {issue}: {err}") from err


def _shared(lst_issues):
    return {"charts.css": CSS, "_headers": HEADERS, "_redirects": "/ /qb/ 302\n",
            "qb/index.html": index_page(lst_issues)}


def _write_shared(public, lst_issues):
    for sPath, sText in _shared(lst_issues).items():
        (public / sPath).write_bytes(sText.encode("utf-8"))


def _match(path, sText):
    if not path.is_file() or path.read_bytes() != sText.encode("utf-8"):
        raise ValueError(f"Unexpected content in {path}")


def check(public, fCheckText=True):
    """Validate every served path. Never copy unrecognized material to a release."""
    _exact(public, {"charts.css", "_headers", "_redirects", "qb"})
    qb = public / "qb"
    if not qb.is_dir():
        raise ValueError(f"Missing {qb}")
    lst_issues = []
    hs_years = set()
    for year in qb.iterdir():
        if year.name == "index.html":
            continue
        if not re.fullmatch(r"[1-9][0-9]{3}", year.name) or not year.is_dir() or _link(year):
            raise ValueError(f"Unexpected archive entry: {year}")
        hs_years.add(year.name)
        hs_weeks = set()
        for issue in year.iterdir():
            if not re.fullmatch(r"w(0[2-9]|1[0-8])", issue.name):
                raise ValueError(f"Unexpected archive entry: {issue}")
            iSeason, iWeek = int(year.name), int(issue.name[1:])
            _exact(issue, {"index.html", "anya.png", "anya.gif"})
            if fCheckText:
                _match(issue / "index.html", week_page(iSeason, iWeek))
            _media(issue, iSeason, iWeek)
            lst_issues.append((iSeason, iWeek))
            hs_weeks.add(issue.name)
        if not hs_weeks:
            raise ValueError(f"Empty season in {year}")
        _exact(year, hs_weeks)
    if not lst_issues:
        raise ValueError("The chart archive is empty.")
    _exact(qb, hs_years | {"index.html"})
    lst_issues.sort(reverse=True)
    if fCheckText:
        for sPath, sText in _shared(lst_issues).items():
            _match(public / sPath, sText)
    return lst_issues


def _identity(public):
    digest = sha256()
    for path in sorted(public.rglob("*")):
        if path.is_file():
            digest.update(path.relative_to(public).as_posix().encode("utf-8") + b"\0")
            digest.update(sha256(path.read_bytes()).digest())
    return digest.hexdigest()[:16]


def stage(iSeason, iWeek, folder, fnRender):
    """A failed render never replaces an earlier preview, even for the same week."""
    key = _key(iSeason, iWeek)
    parent = folder / key
    parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=parent, prefix=".build-") as sTemp:
        public = Path(sTemp) / "site"
        issue = public / "qb" / key
        issue.mkdir(parents=True)
        fnRender(iSeason, iWeek, issue)
        _exact(issue, {"anya.png", "anya.gif"})
        (issue / "index.html").write_bytes(week_page(iSeason, iWeek).encode("utf-8"))
        _write_shared(public, [(iSeason, iWeek)])
        check(public)
        sID = _identity(public)
        preview = parent / sID
        if preview.exists():
            check(preview)
            if _identity(preview) != sID:
                raise ValueError(f"Preview changed on disk: {preview}")
        else:
            public.rename(preview)
        return sID


def prepare(iSeason, iWeek, sID, folder, site, fRebuild=False):
    """Install only the reviewed edition locally. Git and deployment stay separate."""
    key = _key(iSeason, iWeek)
    if not re.fullmatch(r"[0-9a-f]{16}", sID):
        raise ValueError("Use the preview ID printed by stage.")
    preview = folder / key / sID
    if check(preview) != [(iSeason, iWeek)] or _identity(preview) != sID:
        raise ValueError("The preview does not match this cutoff and ID.")
    lock = site / ".prepare.lock"
    try:
        lock.touch(exist_ok=False)
    except FileExistsError as err:
        raise ValueError(f"Another release may be running. Check {lock}") from err
    try:
        _install(preview, key, sID, site, (iSeason, iWeek), fRebuild)
    finally:
        lock.unlink()


def _install(preview, key, sID, site, edition, fRebuild):
    public = site / "public"
    backup = site / ".previous-public"
    if backup.exists():
        raise ValueError(f"Inspect the previous interrupted release in {backup}")
    lst_issues = check(public, not fRebuild) if public.exists() else []
    source = preview / "qb" / key
    fArchived = edition in lst_issues
    if fArchived:
        for sName in ("anya.png", "anya.gif"):
            if (source / sName).read_bytes() != (public / "qb" / key / sName).read_bytes():
                raise ValueError(f"Refusing to replace archived charts for {key}")
        if not fRebuild:
            return
    sBefore = _identity(public) if lst_issues else None

    # Build beside public so both renames stay on the same volume.
    with TemporaryDirectory(dir=site, prefix=".prepare-") as sTemp:
        new = Path(sTemp) / "site"
        if lst_issues:
            shutil.copytree(public, new)
        if fRebuild:
            for iSeason, iWeek in lst_issues:
                path = new / "qb" / _key(iSeason, iWeek) / "index.html"
                path.write_bytes(week_page(iSeason, iWeek).encode("utf-8"))
        if not fArchived:
            shutil.copytree(source, new / "qb" / key)
            lst_issues.append(edition)
        _write_shared(new, sorted(lst_issues, reverse=True))
        check(new)
        if _identity(source) != _identity(new / "qb" / key) or _identity(preview) != sID:
            raise ValueError("Preview changed during preparation.")
        if public.exists():
            if _identity(public) != sBefore:
                raise ValueError("The archive changed during preparation.")
            public.rename(backup)
        try:
            new.rename(public)
        except OSError:
            if backup.exists():
                backup.rename(public)
            raise
        if backup.exists():
            shutil.rmtree(backup)
