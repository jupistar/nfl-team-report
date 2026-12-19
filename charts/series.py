"""Render cumulative QB scatterplots and an animated GIF against a fixed cutoff."""
import argparse
from math import hypot
import os
from pathlib import Path
import tempfile

import matplotlib as mpl
from PIL import Image

from common import nfl_common as nfl
from qb.season import read_season
from .any_a import save_png, symbols
from .layout import Box, place
from .plot import FRAME, GREY, HEAVY, HEIGHT, NAVY, ORANGE, RUST, SEMI, STYLE, WIDTH, Plot
from .ratings import progression


def highlighted(groups, name):
    search = (name or "Bo Nix").casefold()
    matches = {row.player_id for group in groups for row in group
               if search in (row.player_id.casefold(), row.name.casefold())}
    if not name and not matches:
        return None
    if len(matches) != 1:
        raise ValueError(f"Expected one qualifying QB matching {name!r}. Use a full name or GSIS ID.")
    return matches.pop()


def heading(plot, year, week, through, rows, target):
    right = FRAME.right
    plot.rect(0, 0, WIDTH, 49, NAVY)
    plot.text(55, 23, f"{year} NFL    /    SEASON TO DATE", 21, "white")
    plot.text(right, 23, f"{len(rows)} QUALIFYING QUARTERBACKS", 20, "white", align="right")
    step = WIDTH / through
    for i in range(through):
        plot.rect(i*step, 49, step-2, 7, ORANGE if i < week else "#D7E2EA")
    plot.text(53, 97, "Actual vs. expected ANY/A", 51, NAVY, HEAVY)
    plot.text(right, 97, f"WEEK {week:02d}", 46, RUST, HEAVY, "right")
    if target:
        rank = rows.index(target)+1
        name = target.name
        size = min(25, 25 * 225 / plot.measure(name, 25, HEAVY)[0])
        plot.text(55, 150, name, size, RUST, HEAVY)
        diff = f"{target.differential:+.2f}".replace("-", "−")
        metrics = [(296, f"{target.actual:.2f} actual"), (488, f"{target.expected:.2f} expected"),
                   (728, f"{diff} difference"), (967, f"Rank {rank} of {len(rows)}")]
        for x, value in metrics:
            plot.line(x-18, 140, x-18, 163, "#B8CAD9", 1.5)
            plot.text(x, 150, value, 22, NAVY)
    else:
        plot.text(55, 150, f"Cumulative through Week {week}    /    Expected ANY/A held at Week {through}", 23, GREY)
    plot.line(55, 1304, right, 1304, "#B4C6D4", 1.4)
    plot.text(55, 1336, f"Actual ANY/A accumulates week by week. Each QB’s expected ANY/A stays fixed at his Week {through} value.",
              19, GREY)
    plot.text(55, 1373, "Minimum 18 offensive snaps per team game    •    Data from nflverse and PFR", 17, GREY)
    plot.text(right, 1373, "ESPN logos show the team at each cutoff", 17, GREY, align="right")


def layout(plot, rows, logos, target):
    # The full-season axes leave less room around clustered marks. Keep the
    # largest readable layout unless the leader lines would become too long.
    bounds = Box(FRAME.left+4, FRAME.top+4, FRAME.right-4, FRAME.bottom-4)
    occupied = [Box.centered(plot.x(r.expected), plot.y(r.actual), 48, 38) for r in rows]
    caption = plot.equality_label(occupied)
    reserved = [caption] if caption else []
    best = None
    for scale in (.84, .80, .75):
        items = symbols(plot, rows, target, logos, False, scale)
        try:
            positions = place([item.mark for item in items.values()], bounds, reserved, plot.diagonal)
        except ValueError:
            continue
        longest = max((hypot(p.leader.x - p.leader.end_x, p.leader.y - p.leader.end_y)
                       for p in positions if p.leader), default=0)
        penalty = longest + 90 * sum(plot.diagonal.hits(p.text) for p in positions)
        if best is None or penalty < best[0]:
            best = penalty, items, positions
        if penalty < 110:
            break
    if best is None:
        raise ValueError("No clear layout for this frame.")
    return best[1:]


def draw_frame(groups, week, year, logos, player_id, out):
    rows = groups[week-1]
    target = next((r for r in rows if r.player_id == player_id), None)
    # Both dimensions must use the same limits in every frame.
    plot = Plot([r for group in groups for r in group])
    plot.grid()
    heading(plot, year, week, len(groups), rows, target)
    if target:
        x = plot.x(target.expected)
        plot.line(x, FRAME.top, x, FRAME.bottom, "#EF9E71", 1.6, 0, (0, (3, 4)))
    items, positions = layout(plot, rows, logos, target)
    for p in positions:
        if p.leader:
            plot.connector(p.leader, p.mark.key == player_id)
    for p in positions:
        items[p.mark.key].draw(plot, p)
    if len(plot.ax.images) != len(rows):
        raise ValueError(f"Incomplete chart for Week {week}.")
    save_png(plot, year, week, out)
    return positions


def animation(paths, gif):
    """Index every frame against a single palette so unchanged areas stay still."""
    frames = []
    for path in paths:
        with Image.open(path) as png:
            frame = png.convert("RGB").resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)
            frames.append(frame)
    # Subsample every frame equally to keep rare team colors in the palette.
    samples = Image.new("RGB", (WIDTH//5, (HEIGHT//5) * len(frames)))
    for i, frame in enumerate(frames):
        samples.paste(frame.resize((WIDTH//5, HEIGHT//5), Image.Resampling.NEAREST),
                      (0, i * (HEIGHT//5)))
    palette = samples.quantize(colors=256, method=Image.Quantize.MEDIANCUT)
    indexed = [frame.quantize(palette=palette, dither=Image.Dither.NONE) for frame in frames]
    delays = [2000] * len(frames)
    delays[-1] = 4000
    file = tempfile.NamedTemporaryFile(dir=gif.parent, delete=False, suffix=".part")
    temp = Path(file.name)
    try:
        with file:
            indexed[0].save(file, "GIF", save_all=True, append_images=indexed[1:],
                            duration=delays, loop=0, disposal=1, optimize=False)
        with Image.open(temp) as check:
            if check.n_frames != len(paths) or check.info.get("loop") != 0:
                raise ValueError("GIF frame count or loop setting failed validation.")
            for i, image in enumerate(indexed):
                check.seek(i)
                if (check.info.get("duration") != delays[i] or
                        check.convert("RGB").tobytes() != image.convert("RGB").tobytes()):
                    raise ValueError(f"GIF failed validation at Week {i+1}.")
        os.replace(temp, gif)
    finally:
        temp.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--season", type=int, default=nfl.current_season())
    parser.add_argument("--through", type=int, choices=range(2, 19), help="Default: latest complete week")
    parser.add_argument("--qb", help="Full name or GSIS ID to highlight (default Bo Nix if qualified)")
    parser.add_argument("--data-dir", type=Path, default=nfl.DATASETS)
    parser.add_argument("--out-dir", type=Path, default=nfl.OUTPUT)
    parser.set_defaults(schedule=None, pbp=None, snap_counts=None, roster=None)
    args = parser.parse_args()
    try:
        year = args.season
        season = read_season(year, args, True)
        through = args.through or season.last_week()
        groups = progression(season, through)
        player_id = highlighted(groups, args.qb)
        suffix = f"_{player_id}" if args.qb else ""
        folder = args.out_dir / str(year) / "qb" / "charts" / f"through_w{through:02d}{suffix}"
        paths = []
        with mpl.rc_context(STYLE):
            for week in range(1, through+1):
                out = folder / f"qb_any_a_{year}_w{week:02d}.png"
                placed = draw_frame(groups, week, year, args.data_dir / "logos", player_id, out)
                paths.append(out)
                print(f"{out.name} | {len(placed)} QBs | {sum(p.leader is not None for p in placed)} leaders")
        gif = folder / f"qb_any_a_{year}_w01-w{through:02d}.gif"
        animation(paths, gif)
        print(f"{gif} | {len(paths)} frames verified")
    except (OSError, ValueError) as err:
        parser.error(str(err))


if __name__ == "__main__":
    main()
