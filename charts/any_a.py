"""Generate a season-to-date actual vs. expected ANY/A scatterplot offline."""
import argparse
from collections import Counter
from dataclasses import dataclass
import os
from pathlib import Path
import tempfile

import matplotlib as mpl

from common import nfl_common as nfl
from qb.season import read_season
from .layout import Box, Mark, place
from .plot import COND, DARK, FRAME, GREY, HEAVY, NAVY, ORANGE, RUST, SEMI, STYLE, Plot, logo_shape
from .ratings import ratings


@dataclass
class Symbol:
    mark: Mark
    path: Path
    size: float
    label: str
    detail: str
    selected: bool
    scale: float = 1.

    def draw(self, plot, placement):
        plot.logo(self.path, self.size, placement, self.selected)
        box = placement.text
        x, y = box.center
        align = "center"
        if self.detail:
            if placement.side == "L":
                align, x = "right", box.right
            if placement.side == "R":
                align, x = "left", box.left
            plot.text(x, y+13, self.detail, 17, GREY, SEMI, align, halo=True)
            y -= 12
        if self.selected:
            plot.text(x, y, self.label, 24*self.scale, RUST, HEAVY, align, halo=True)
        else:
            plot.text(x, y, self.label, 23*self.scale, DARK, COND, align, halo=True)


def symbols(plot, rows, target, logos, details, scale=1.):
    counts = Counter(r.label for r in rows)
    result = {}
    for rank, row in enumerate(rows, 1):
        selected = row is target
        path = logos / (row.team + ".png")
        width, height = logo_shape(path)
        label = row.name if selected or counts[row.label] > 1 else row.label
        tw, th = plot.measure(label, 24*scale, HEAVY) if selected else plot.measure(label, 23*scale, COND)
        # Keep taller crests and wide wordmarks visually balanced.
        size = .9 * (41 + 27 * max(0, width - height))
        note = ""
        if details and rank <= 2 and not selected:
            size *= 1.2
            note = f"{row.differential:+.2f}   /   {row.count} attempts + sacks"
            note_width, note_height = plot.measure(note, 17, SEMI)
            tw, th = max(tw, note_width), max(th + 24, note_height + 26)
        if selected:
            size = .9 * 58
            w, h = max(65, size*width+12), max(45, size*height+12)
        else:
            w, h = size*width, size*height
        w, h, size = w*scale, h*scale, size*scale
        key = row.player_id
        mark = Mark(key, plot.x(row.expected), plot.y(row.actual), w, h, tw, th,
                    2 if selected else int(bool(note)), oval=selected)
        result[key] = Symbol(mark, path, size, label, note, selected, scale)
    return result


def summary(plot, rows, target, occupied):
    """Keep the highlighted passer's summary in unused plotting space."""
    if target is None:
        return None
    rank = rows.index(target) + 1
    suffix = "TH" if 11 <= rank % 100 <= 13 else {1:"ST", 2:"ND", 3:"RD"}.get(rank % 10, "TH")
    title = f"{target.name.upper()}    /    {rank}{suffix} OF {len(rows)} BY DIFFERENTIAL"
    font_size = min(18, 18 * 410 / plot.measure(title, 18, SEMI)[0])
    for y in (340, 226, 1064, 925, 470, 605, 750):
        for x in (638, 142, 369):
            box = Box(x-7, y-10, x+450, y+116)
            if plot.diagonal.hits(box, 8) or any(box.touches(b, 8) for b in occupied):
                continue
            plot.rect(x, y, 5, 105, ORANGE, 2)
            plot.text(x+26, y+9, title, font_size, RUST, halo=True)
            fields = ((26, f"{target.actual:.2f}", "Actual", NAVY),
                      (162, f"{target.expected:.2f}", "Expected", NAVY),
                      (315, f"{target.differential:+.2f}".replace("-", "−"), "Difference", RUST))
            for dx, value, caption, color in fields:
                plot.text(x+dx, y+54, value, 38, color, HEAVY, halo=True)
                plot.text(x+dx, y+93, caption, 18, GREY, halo=True)
            return box
    # Dense fields can leave no open rectangle for the full summary.
    plot.subtitle = (f"{title}     •     {target.actual:.2f} actual     /     "
                     f"{target.expected:.2f} expected     /     {target.differential:+.2f} difference")
    return None


def arrange(plot, rows, logos, target):
    items = symbols(plot, rows, target, logos, True)
    occupied = [Box.centered(m.x, m.y, m.width, m.height) for m in (s.mark for s in items.values())]
    fixed = []
    info = summary(plot, rows, target, occupied)
    if info:
        fixed.append(info)
    caption = plot.equality_label(occupied + fixed)
    if caption:
        fixed.append(caption)
    frame = Box(FRAME.left+4, FRAME.top+4, FRAME.right-4, FRAME.bottom-4)
    try:
        placements = place([s.mark for s in items.values()], frame, fixed, plot.diagonal)
    except ValueError:
        # For unusually dense plots keep every name, dropping the two optional sample notes.
        items = symbols(plot, rows, target, logos, False)
        placements = place([s.mark for s in items.values()], frame, fixed, plot.diagonal)
    return items, placements


def render(rows, year, week, logos, target, out):
    """Write only a fully rendered PNG. Keep the previous output if rendering fails."""
    with mpl.rc_context(STYLE):
        plot = Plot(rows)
        items, placements = arrange(plot, rows, logos, target)
        plot.axes(year, week, len(rows))
        for p in placements:
            if p.leader:
                plot.connector(p.leader)
        for p in placements:
            items[p.mark.key].draw(plot, p)
        if len(plot.ax.images) != len(rows):
            raise ValueError("Incomplete scatterplot.")
        save_png(plot, year, week, out)
    return placements


def save_png(plot, year, week, out):
    out.parent.mkdir(parents=True, exist_ok=True)
    file = tempfile.NamedTemporaryFile(dir=out.parent, delete=False, suffix=".part")
    temp = Path(file.name)
    try:
        with file:
            plot.canvas.print_png(file, metadata={"Title": f"Actual vs. expected ANY/A | {year} Week {week}"})
        os.replace(temp, out)
    finally:
        temp.unlink(missing_ok=True)
        plot.fig.clear()


def select(rows, name):
    search = (name or "Bo Nix").casefold()
    matches = [r for r in rows if search in (r.name.casefold(), r.player_id.casefold())]
    if not name and not matches:
        return None
    if len(matches) != 1:
        raise ValueError(f"Expected one qualifying QB matching {name!r}. Use a full name or GSIS ID.")
    return matches[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--season", type=int, default=nfl.current_season())
    parser.add_argument("--week", type=int, choices=range(2, 19), help="Default is the last complete week")
    parser.add_argument("--qb", help="Full name or GSIS ID to highlight (default Bo Nix if qualified)")
    parser.add_argument("--data-dir", type=Path, default=nfl.DATASETS)
    parser.add_argument("--out-dir", type=Path, default=nfl.OUTPUT)
    parser.set_defaults(schedule=None, pbp=None, snap_counts=None, roster=None)
    args = parser.parse_args()
    try:
        season = read_season(args.season, args, True)
        week = args.week or season.last_week()
        rows = ratings(season, week)
        target = select(rows, args.qb)
        suffix = f"_{target.player_id}" if args.qb else ""
        folder = args.out_dir / str(args.season) / "qb" / "charts"
        out = folder / f"qb_any_a_vs_expected_{args.season}_w{week:02d}{suffix}_auto.png"
        placements = render(rows, args.season, week, args.data_dir / "logos", target, out)
    except (OSError, ValueError) as err:
        parser.error(str(err))
    moved = sum(p.leader is not None for p in placements)
    print(f"{out} | {len(rows)} QBs | {len(rows)-moved} centered logos | {moved} leader lines")


if __name__ == "__main__":
    main()
