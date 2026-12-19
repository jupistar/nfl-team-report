"""Print-resolution drawing in display points, with the same font measurements used for layout."""
from functools import lru_cache
from math import atan2, ceil, degrees, floor

from matplotlib import patheffects as pe
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.font_manager import FontProperties
from matplotlib.patches import Circle, Ellipse, Polygon, Rectangle
from PIL import Image

from .layout import Box, Segment

WIDTH, HEIGHT = 1200, 1410
FRAME = Box(99, 189, 1141, 1200)
NAVY, GREY, DARK = "#0A284A", "#4A6279", "#1D394E"
ORANGE, RUST, GRID = "#E64A0A", "#BA3C04", "#CEDCE6"
ABOVE, BELOW = "#F3F8FC", "#FAFBFC"
FONT, SEMI = "Segoe UI", "Segoe UI Semibold"
HEAVY, COND = "Franklin Gothic Heavy", "Franklin Gothic Demi Cond"
STYLE = {"text.hinting": "none", "text.antialiased": True, "path.snap": False}


@lru_cache(maxsize=128)
def logo_shape(path):
    """Use the visible area of a transparent logo for collision checks."""
    with Image.open(path) as im:
        if im.width != im.height or "A" not in im.getbands():
            raise ValueError(f"Need a square transparent PNG for {path.name}")
        bounds = im.getchannel("A").getbbox()
        if not bounds:
            raise ValueError(f"Empty logo in {path}")
        x0, y0, x1, y1 = bounds
        return max(1 - 2*x0/im.width, 2*x1/im.width - 1), max(1 - 2*y0/im.height, 2*y1/im.height - 1)


def ticks(low, high, step):
    for i in range(ceil(low / step), floor(high / step) + 1):
        yield i * step


class Plot:
    def __init__(self, rows):
        self.fig = Figure((WIDTH / 72, HEIGHT / 72), dpi=144, facecolor="white")
        self.canvas = FigureCanvasAgg(self.fig)
        self.ax = self.fig.add_axes([0, 0, 1, 1])
        self.ax.set_xlim(0, WIDTH)
        self.ax.set_ylim(HEIGHT, 0)
        self.ax.set_axis_off()
        self.subtitle = ""
        xs = [r.expected for r in rows]
        ys = [r.actual for r in rows]
        pad = max(.08, .052 * (max(xs) - min(xs)))
        self.xmin = floor((min(xs) - pad) * 10) / 10
        self.xmax = ceil((max(xs) + pad) * 10) / 10
        pad = max(.3, .045 * (max(ys) - min(ys)))
        self.ymin = floor(min(min(ys) - pad, self.xmin))
        self.ymax = ceil(max(max(ys) + pad, self.xmax))
        self.diagonal = Segment(FRAME.left, self.y(self.xmin), FRAME.right, self.y(self.xmax))

    def x(self, value):
        span = (value - self.xmin) / (self.xmax - self.xmin)
        return FRAME.left + span * (FRAME.right - FRAME.left)

    def y(self, value):
        span = (value - self.ymin) / (self.ymax - self.ymin)
        return FRAME.bottom - span * (FRAME.bottom - FRAME.top)

    def background(self, x, y):
        return ABOVE if self.diagonal.side(x, y) < 0 else BELOW

    def text(self, x, y, content, size, color, family=SEMI, align="left", angle=0, halo=False):
        style = FontProperties(family=family, size=size)
        artist = self.ax.text(x, y, content, ha=align, va="center", color=color,
                              fontproperties=style, rotation=angle, rotation_mode="anchor", zorder=7)
        if halo:
            artist.set_path_effects([pe.withStroke(linewidth=4, foreground=self.background(x, y))])
        return artist

    @staticmethod
    def extent(artist):
        box = artist.get_window_extent().transformed(artist.axes.transData.inverted())
        return Box(box.xmin, box.ymin, box.xmax, box.ymax)

    def measure(self, content, size, family):
        artist = self.text(0, 0, content, size, DARK, family)
        box = self.extent(artist)
        artist.remove()
        return box.right - box.left, box.bottom - box.top

    def line(self, x, y, end_x, end_y, color=GRID, width=1, level=0, style="-"):
        self.ax.plot([x, end_x], [y, end_y], lw=width, color=color,
                     zorder=level, linestyle=style, solid_capstyle="round")

    def rect(self, x, y, width, height, color, level=0):
        self.ax.add_patch(Rectangle((x, y), width, height, fc=color, ec="none", zorder=level))

    def grid(self):
        left, top, right, bottom = FRAME
        self.rect(left, top, right-left, bottom-top, BELOW, -5)
        points = [(left, top), (right, top), (right, self.diagonal.end_y), (left, self.diagonal.y)]
        self.ax.add_patch(Polygon(points, closed=True, fc=ABOVE, ec="none", zorder=-4))
        for value in ticks(self.ymin, self.ymax, max(1, ceil((self.ymax-self.ymin) / 10))):
            yy = self.y(value)
            self.line(left, yy, right, yy)
            self.text(left-17, yy, str(value), 21, GREY, align="right")
        step = next(s for s in (.1, .2, .5, 1, 2, 5, 10, 20, 50, 100)
                    if self.xmax - self.xmin <= s * 6)
        for value in ticks(self.xmin, self.xmax, step):
            xx = self.x(value)
            self.line(xx, top, xx, bottom)
            self.text(xx, bottom+24, f"{value:.1f}", 21, GREY, align="center")
            if value + step / 2 < self.xmax:
                minor = self.x(value + step / 2)
                self.line(minor, top, minor, bottom, "#DAE4EC", .9, 0, (0, (3, 5)))
        self.line(left, top, left, bottom, "#A1B6C8", 1.3)
        self.line(left, bottom, right, bottom, "#A1B6C8", 1.3)
        self.line(*self.diagonal, "#47677F", 2.4, 1, (0, (6, 4.5)))
        self.text(28, (top+bottom)/2, "Actual ANY/A", 26, NAVY, align="center", angle=90)
        self.text((right+left)/2, bottom+65, "Expected ANY/A", 26, NAVY, align="center")
        self.text(left, bottom+64, "Tougher defenses", 20, GREY)
        self.text(right, bottom+64, "Easier defenses", 20, GREY, align="right")

    def axes(self, year, week, count):
        self.grid()
        right = FRAME.right
        self.rect(55, 35, 7, 22, ORANGE)
        self.text(75, 45, f"{year} NFL    /    THROUGH WEEK {week}", 20, NAVY)
        self.text(right, 45, f"{count} QUALIFYING QUARTERBACKS", 20, GREY, align="right")
        self.text(53, 99, "Actual vs. expected ANY/A", 55, NAVY, HEAVY)
        if self.subtitle:
            size = min(21, 1080 * 21 / self.measure(self.subtitle, 21, SEMI)[0])
            self.text(56, 151, self.subtitle, size, RUST, SEMI)
        else:
            self.text(56, 151, "Adjusted net yards per attempt against the pass defenses each quarterback faced",
                      23, GREY, FONT)
        self.line(55, 1304, right, 1304, "#B4C6D4", 1.4)
        self.text(55, 1335, "Expected ANY/A uses what each defense allowed in its other games, "
                  "weighted by the QB’s attempts plus sacks.", 18, GREY, FONT)
        self.text(55, 1373, "Minimum 18 offensive snaps per team game    •    Data from nflverse and PFR", 17, GREY)
        self.text(right, 1373, "ESPN logos show the latest team", 17, GREY, align="right")

    def equality_label(self, blocked):
        line = self.diagonal
        angle = degrees(atan2(line.y - line.end_y, line.end_x - line.x))
        for t in (.85, .15, .7, .3, .5):
            x = line.x + t * (line.end_x - line.x)
            for dy in (-19, 19):
                y = line.y + t * (line.end_y - line.y) + dy
                artist = self.text(x, y, "Actual = expected", 21, "#3F5F76", SEMI, "center", angle, True)
                box = self.extent(artist)
                if FRAME.contains(box) and not any(box.touches(b, 5) for b in blocked):
                    return box
                artist.remove()
        return None

    def connector(self, leader, highlight=False):
        self.line(*leader, ORANGE if highlight else "#71879A", 2.5 if highlight else 1.7, 2)
        self.ax.add_patch(Circle((leader.x, leader.y), 5 if highlight else 4.5,
                                 fc=ORANGE if highlight else "#25435B", ec="white", lw=1.5, zorder=5))

    def logo(self, path, size, placement, selected):
        box = placement.logo
        x, y = box.center
        if selected:
            self.ax.add_patch(Ellipse((x, y), box.right-box.left-3, box.bottom-box.top-3,
                                      fc="white", ec=ORANGE, lw=3, zorder=4))
        half = size / 2
        with Image.open(path) as im:
            self.ax.imshow(im, extent=[x-half, x+half, y+half, y-half],
                           aspect="auto", interpolation="lanczos", zorder=6)
