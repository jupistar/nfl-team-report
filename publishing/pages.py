"""Static pages shared by the local preview and the public chart archive."""

SITE = "https://charts.systemology.net/qb/"


def _directory(iSeason: int, iWeek: int) -> str:
    return f"{iSeason}/w{iWeek:02d}/"


def _archive(lst_issues: list[tuple[int, int]]) -> str:
    lst_rows = []
    iYear = None
    for iSeason, iWeek in lst_issues:
        if iSeason != iYear:
            if iYear is not None:
                lst_rows.append("</ol>")
            lst_rows.append(f'<h3>{iSeason}</h3><ol>')
            iYear = iSeason
        sPath = _directory(iSeason, iWeek)
        lst_rows.append(
            f'<li><a href="{sPath}index.html" aria-label="{iSeason} through Week {iWeek}">'
            f'W{iWeek:02d}</a></li>'
        )
    lst_rows.append("</ol>")
    return "\n".join(lst_rows)


def index_page(lst_issues: list[tuple[int, int]]) -> str:
    """Lead with the newest cutoff, regardless of publication order."""
    if not lst_issues:
        raise ValueError("The chart archive needs at least one week.")
    lst_sorted = sorted(set(lst_issues), reverse=True)
    iSeason, iWeek = lst_sorted[0]
    return _page(iSeason, iWeek, _archive(lst_sorted))


def week_page(iSeason: int, iWeek: int) -> str:
    return _page(iSeason, iWeek, "")


def _page(iSeason: int, iWeek: int, sArchive: str) -> str:
    sPath = _directory(iSeason, iWeek)
    sImage = f"{SITE}{sPath}anya.png"
    sTitle = f"NFL quarterback efficiency through Week {iWeek} · {iSeason}"
    sAlt = f"Actual versus expected ANY/A for qualifying quarterbacks through Week {iWeek} of {iSeason}"
    sDescription = ("Compare each quarterback’s adjusted net yards per attempt (ANY/A) "
                    "with what his opponents allowed in their other games.")
    if sArchive:
        sCanonical = SITE
        sStyle = "../charts.css"
        sAssets = sPath
        sBack = "#archive"
        sLabel = "Latest"
        sMore = f"""<nav id="archive" aria-label="Week archive">
<h2>Week archive</h2>
{sArchive}
</nav>"""
    else:
        sCanonical = SITE + sPath
        sStyle = "../../../charts.css"
        sAssets = ""
        sBack = "../../index.html#archive"
        sLabel = "NFL"
        sMore = ""

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{sTitle}</title>
<link rel="canonical" href="{sCanonical}">
<link rel="stylesheet" href="{sStyle}">
<meta name="description" content="{sDescription}">
<meta property="og:type" content="website">
<meta property="og:title" content="{sTitle}">
<meta property="og:description" content="{sDescription}">
<meta property="og:url" content="{sCanonical}">
<meta property="og:image" content="{sImage}">
<meta property="og:image:alt" content="{sAlt}">
</head>
<body>
<header>
<div>
<strong><svg width="30" height="24" viewBox="0 0 30 24" aria-hidden="true">
<path d="M1 22L29 2" stroke="currentColor" stroke-width="2" stroke-dasharray="4 3"/>
<g fill="#ff793e"><circle cx="7" cy="8" r="4"/><circle cx="23" cy="16" r="4"/></g>
</svg>QB charts</strong>
<a href="{sBack}">Week archive &#8594;</a>
</div>
</header>
<main>
<section class="intro">
<p class="kicker">{sLabel} &nbsp;/&nbsp; {iSeason} &nbsp;/&nbsp; Through Week {iWeek}</p>
<h1>Passing efficiency</h1>
<p>{sDescription}</p>
<div class="actions">
<a href="{sAssets}anya.gif">&#9654; Watch Weeks 1–{iWeek} <small>GIF</small></a>
<a href="{sAssets}anya.png">Full size <small>PNG</small></a>
</div>
</section>
<figure>
<a href="{sAssets}anya.png" aria-label="Open full-size chart">
<img src="{sAssets}anya.png" width="2400" height="2820" alt="{sAlt}">
</a>
</figure>
<div class="notes">
{sMore}
<section>
<h2>Reading the chart</h2>
<p>Above the dashed line, a quarterback beat expectations. The vertical gap measures
how much he gained or lost per attempt against that benchmark.</p>
<p>For each game, we calculate the defense’s ANY/A allowed through Week {iWeek},
excluding that game. We average those values, weighting each by the quarterback’s
pass attempts plus sacks in that game.</p>
<p>In the animation, actual ANY/A accumulates each week. Expected ANY/A stays
fixed at the Week {iWeek} benchmark, even in the early frames.</p>
</section>
</div>
</main>
<footer>Data from nflverse and Pro Football Reference. Team logos via ESPN.</footer>
</body>
</html>
"""


CSS = """* { box-sizing: border-box; }
body {
  margin: 0;
  background: #f3f6f9;
  color: #334f68;
  font: 1rem/1.55 system-ui, sans-serif;
}
a { color: #0d4879; text-underline-offset: .2em; }
a:focus-visible { outline: 3px solid #ef5913; outline-offset: 4px; }
header { background: #0a2948; color: white; }
header div, main, footer { width: min(94%, 78rem); margin: 0 auto; }
header div, header strong { display: flex; align-items: center; gap: .75rem; }
header div { min-height: 4rem; justify-content: space-between; }
header strong { font-size: 1.22rem; letter-spacing: -.04em; }
header a { color: white; font-size: .92rem; }
main {
  display: grid;
  grid-template-columns: minmax(0, 2fr) minmax(21rem, 1fr);
  grid-template-rows: auto 1fr;
  gap: 1.8rem clamp(1.5rem, 4vw, 3.5rem);
  align-items: start;
  margin-block: 2.6rem;
}
h1, h2, h3 { color: #0a2948; letter-spacing: -.035em; line-height: 1.1; margin: 0; }
h1 { font-size: clamp(2rem, 3.7vw, 3.6rem); max-width: 10em; }
h2 { font-size: 1.23rem; }
h3 { font-size: 1rem; margin-top: 1.3rem; }
p { margin: .85rem 0 0; }
.kicker {
  margin: 0 0 1rem;
  padding-left: .7rem;
  border-left: .26rem solid #fa5400;
  font-weight: 700;
  font-size: .8rem;
  letter-spacing: .04em;
  text-transform: uppercase;
}
figure {
  grid-column: 1;
  grid-row: 1 / 3;
  margin: 0;
  border: 1px solid #d8e1e9;
  background: white;
}
figure a, img { display: block; }
img { width: 100%; height: auto; }
.actions, ol { display: flex; flex-wrap: wrap; gap: .5rem; }
.actions { margin-top: 1.4rem; }
.actions a, li a {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: .5em;
  min-height: 2.8rem;
  padding: .55rem .85rem;
  background: white;
  border: 1px solid #adc1d3;
  border-radius: .25rem;
  font-size: .9rem;
  font-weight: 650;
  text-decoration: none;
}
.actions a:first-child { color: white; background: #0d4879; border-color: #0d4879; }
.actions a:hover, li a:hover { color: white; background: #0a2948; }
small { font-size: .7rem; letter-spacing: .04em; }
nav { scroll-margin: 1.5rem; margin-bottom: 1.75rem; }
ol { padding: 0; margin: .6rem 0 0; list-style: none; }
li a { font-variant-numeric: tabular-nums; padding-inline: .68rem; }
.notes section, footer { padding-top: 1.5rem; border-top: 1px solid #c9d6e1; }
footer { font-size: .85rem; padding-bottom: 2rem; }
@media (max-width: 54rem) {
  header div, main, footer { width: min(92%, 40rem); }
  main { display: block; margin-block: 1.5rem; }
  h1 { max-width: none; }
  figure { margin: 1.5rem 0; }
  .kicker { margin-bottom: .6rem; }
  .actions a { padding-inline: .65rem; font-size: .86rem; }
  .actions { margin-top: 1rem; }
}
"""
