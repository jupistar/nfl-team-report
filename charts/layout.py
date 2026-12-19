"""Place chart symbols and text in display points, independent of team and week."""
from dataclasses import dataclass
from math import ceil, cos, hypot, pi, sin
from typing import NamedTuple, Optional


class Box(NamedTuple):
    left: float
    top: float
    right: float
    bottom: float

    @classmethod
    def centered(cls, x, y, width, height):
        return cls(x - width / 2, y - height / 2, x + width / 2, y + height / 2)

    @property
    def center(self):
        return ((self.left + self.right) / 2, (self.top + self.bottom) / 2)

    def contains(self, other):
        return (self.left <= other.left and self.top <= other.top and
                self.right >= other.right and self.bottom >= other.bottom)

    def touches(self, other, gap=0):
        return (self.left <= other.right + gap and self.right >= other.left - gap and
                self.top <= other.bottom + gap and self.bottom >= other.top - gap)


class Oval(Box):
    """An outlined highlight has clear corners outside the ellipse."""

    def touches(self, other, gap=0):
        x, y = self.center
        dx = max(0, other.left - x, x - other.right)
        dy = max(0, other.top - y, y - other.bottom)
        return (dx / (self.right-x+gap))**2 + (dy / (self.bottom-y+gap))**2 <= 1

    def hits_line(self, line, gap):
        x, y = self.center
        rx, ry = self.right - x + gap, self.bottom - y + gap
        ux, uy = (line.x-x) / rx, (line.y-y) / ry
        vx, vy = (line.end_x-line.x) / rx, (line.end_y-line.y) / ry
        length_sq = vx*vx + vy*vy
        t = min(1, max(0, -(ux*vx + uy*vy) / length_sq)) if length_sq else 0
        return (ux+t*vx)**2 + (uy+t*vy)**2 <= 1


class Segment(NamedTuple):
    x: float
    y: float
    end_x: float
    end_y: float

    def hits(self, box, gap=0):
        if isinstance(box, Oval):
            return box.hits_line(self, gap)
        # Clip the segment's parameter interval to each axis of the rectangle.
        low, high = 0., 1.
        for a, b, start, stop in ((self.x, self.end_x, box.left, box.right),
                                  (self.y, self.end_y, box.top, box.bottom)):
            if a == b:
                if not start - gap <= a <= stop + gap:
                    return False
            else:
                entry = (start - gap - a) / (b - a)
                exit_at = (stop + gap - a) / (b - a)
                low = max(low, min(entry, exit_at))
                high = min(high, max(entry, exit_at))
                if low > high:
                    return False
        return True

    def side(self, x, y):
        return (self.end_x - self.x) * (y - self.y) - (self.end_y - self.y) * (x - self.x)

    def crosses(self, other):
        # Exact ties can share an origin, but the leaders must fan out.
        if (self.x, self.y) == (other.x, other.y):
            dot = ((self.end_x - self.x) * (other.end_x - self.x) +
                   (self.end_y - self.y) * (other.end_y - self.y))
            return dot > 0 and abs(self.side(other.end_x, other.end_y)) < .2 * dot
        return (self.side(other.x, other.y) * self.side(other.end_x, other.end_y) < 0 and
                other.side(self.x, self.y) * other.side(self.end_x, self.end_y) < 0)


@dataclass(frozen=True)
class Mark:
    key: str
    x: float
    y: float
    width: float
    height: float
    text_width: float
    text_height: float
    priority: int = 0
    oval: bool = False

    def labels(self, logo):
        x, y = logo.center
        dx = (self.width + self.text_width) / 2 + 6
        dy = (self.height + self.text_height) / 2 + 4
        for side, cx, cy in (("R", x + dx, y), ("L", x - dx, y),
                             ("B", x, y + dy), ("T", x, y - dy)):
            yield side, Box.centered(cx, cy, self.text_width, self.text_height)
        # Keep an edge of a long name aligned with the crest if centering is blocked.
        overhang = (self.text_width - self.width) / 2
        if overhang > 5:
            for side, cy in (("B", y + dy), ("T", y - dy)):
                for cx in (x - overhang, x + overhang):
                    yield side, Box.centered(cx, cy, self.text_width, self.text_height)
        shift = min(12, .36 * self.height)
        for side, cx in (("R", x + dx), ("L", x - dx)):
            for cy in (y + shift, y - shift):
                yield side, Box.centered(cx, cy, self.text_width, self.text_height)


class Placement(NamedTuple):
    mark: Mark
    logo: Box
    text: Box
    side: str
    leader: Optional[Segment]


def offsets():
    yield 0., 0., 0.
    for radius in (35, 44, 55, 68, 84, 105, 132, 165, 210):
        # More angles on the outer rings keep the space between trials small.
        count = 8 * max(2, ceil(radius / 24))
        for i in range(count):
            angle = 2 * pi * i / count
            yield radius, radius * cos(angle), radius * sin(angle)


OFFSETS = tuple(offsets())


def _best(mark, marks, frame, fixed, placed, diagonal, gap):
    anchors = [Box.centered(m.x, m.y, 13, 13) for m in marks if m.key != mark.key]
    # Nearby anchors need a smaller but nonzero exclusion zone. Only exact ties share a start.
    avoid = []
    for m in marks:
        distance = max(abs(mark.x - m.x), abs(mark.y - m.y))
        if distance:
            size = min(13, distance)
            avoid.append(Box.centered(m.x, m.y, size, size))
    own = Box.centered(mark.x, mark.y, 15, 15)
    obstacles = list(fixed)
    leaders = []
    for p in placed:
        obstacles.extend((p.logo, p.text))
        if p.leader:
            leaders.append(p.leader)

    def free(box):
        return (frame.contains(box) and not any(box.touches(b) for b in anchors)
                and not any(box.touches(b, gap) for b in obstacles)
                and not any(line.hits(box, 3) for line in leaders))

    best, best_cost = None, float("inf")
    for dist, dx, dy in OFFSETS:
        # A name above or below its logo is preferable to an unnecessary move.
        cost = dist + 50 if dist else 0.
        if cost >= best_cost:
            break
        x, y = mark.x + dx, mark.y + dy
        shape = Oval if mark.oval else Box
        logo = shape.centered(x, y, mark.width, mark.height)
        if not free(logo):
            continue
        leader = None
        if dist:
            leader = Segment(mark.x, mark.y, x, y)
            if (logo.touches(own) or any(leader.hits(b, 3) for b in obstacles)
                    or any(leader.crosses(line) for line in leaders)
                    or any(leader.hits(b) for b in avoid)):
                continue
            if diagonal and diagonal.side(x, y) * diagonal.side(mark.x, mark.y) < 0:
                # A displaced crest on the wrong side suggests the opposite result.
                continue
        for side, label in mark.labels(logo):
            if label.touches(own) or not free(label) or (leader and leader.hits(label, 3)):
                continue
            score = cost + (10 if side in ("T", "B") else 0)
            lx, ly = label.center
            if side in ("R", "L") and abs(ly-y) > 1:
                score += 6
            if side in ("T", "B") and abs(lx-x) > 1:
                score += 7
            if diagonal and diagonal.hits(label, 2):
                score += 155
            if dist:
                # Extend labels in the direction of travel, away from the cluster.
                score += 12 * (1 - (dx * (lx - x) + dy * (ly - y)) / (dist * hypot(lx - x, ly - y)))
            # Leave breathing room around text. Preserve nearby centers when possible.
            score += 4 * sum(label.touches(b, gap + 7) for b in obstacles)
            score += 8 * sum(label.touches(b, 15) for b in anchors)
            if score < best_cost:
                best = Placement(mark, logo, label, side, leader)
                best_cost = score
    return best


def _quality(placements, diagonal):
    # A long connector can cut across the field even if it clears all the labels.
    # Give the worst fits first choice on the next pass.
    cost = 0.
    retry = set()
    for p in placements:
        if diagonal and diagonal.hits(p.text, 2):
            cost += 180
            retry.add(p.mark.key)
        if p.leader:
            length = hypot(p.leader.x - p.leader.end_x, p.leader.y - p.leader.end_y)
            cost += 35 + length**2 / 60 + p.mark.priority * 95
            if length > 100:
                retry.add(p.mark.key)
        if p.side in ("T", "B"):
            cost += 4
    return cost, retry


def place(marks, frame, fixed=(), diagonal=None):
    """Try crowded locations first. Retry blocked points and keep the best valid layout."""
    marks = tuple(marks)
    if len({m.key for m in marks}) != len(marks):
        raise ValueError("Each mark needs a distinct key.")

    def priority(m):
        crowd = sum(max(0, 95 - hypot(p.x - m.x, p.y - m.y)) for p in marks)
        return -m.priority, -crowd, m.x, m.y, m.key

    order = sorted(marks, key=priority)
    best, best_cost = None, float("inf")
    for gap in (6, 3):
        for _ in range(5):
            placed = []
            for m in order:
                choice = _best(m, marks, frame, fixed, placed, diagonal, gap)
                if choice is None:
                    order.remove(m)
                    order.insert(0, m)
                    break
                placed.append(choice)
            else:
                cost, retry = _quality(placed, diagonal)
                if cost < best_cost:
                    best, best_cost = placed, cost
                updated = sorted(order, key=lambda mark: (-mark.priority, mark.key not in retry))
                if not retry or updated == order:
                    break
                order = updated
        if best is not None:
            return best
    raise ValueError(f"No clear placement for {order[0].key}. Increase the available chart area.")
