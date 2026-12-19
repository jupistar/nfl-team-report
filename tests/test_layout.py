"""Deterministic placement checks in display points, without chart assets."""
import unittest
from itertools import combinations

from charts.layout import Box, Mark, Oval, Segment, place


FRAME = Box(0, 0, 540, 380)


def mark(key, x, y):
    return Mark(key, x, y, 32, 24, 74, 20)


class Layout(unittest.TestCase):
    def test_isolated_logo_stays_on_its_point(self):
        item, = place([mark("a", 200, 150)], FRAME)
        self.assertEqual(item.logo.center, (200, 150))
        self.assertIsNone(item.leader)
        self.assertTrue(FRAME.contains(item.text))
        self.assertFalse(item.logo.touches(item.text))

    def check_cluster(self, marks, fixed=()):
        placed = place(marks, FRAME, fixed)
        self.assertCountEqual([item.mark for item in placed], marks)
        self.assertCountEqual(placed, place(marks[::-1], FRAME, fixed))
        boxes = [box for item in placed for box in (item.logo, item.text)]
        for box in boxes:
            self.assertTrue(FRAME.contains(box))
        for first, second in combinations(boxes + list(fixed), 2):
            self.assertFalse(first.touches(second), (first, second))

        for item in placed:
            line = item.leader
            self.assertIsNotNone(line)
            origin = item.mark.x, item.mark.y
            self.assertEqual((line.x, line.y), origin)
            self.assertTrue(item.logo.contains(Box.centered(line.end_x, line.end_y, 0, 0)))
            for box in boxes + list(fixed):
                if box != item.logo:
                    self.assertFalse(line.hits(box), (line, box))
            for other in marks:
                if (other.x, other.y) != origin:
                    anchor = Box.centered(other.x, other.y, 2, 2)
                    self.assertFalse(line.hits(anchor), (line, anchor))
        for first, second in combinations(placed, 2):
            self.assertFalse(first.leader.crosses(second.leader), (first, second))

    def test_leaders_can_clear_the_corners_of_an_oval_highlight(self):
        oval = Oval.centered(100, 100, 80, 40)
        self.assertFalse(Segment(134, 118, 175, 160).hits(oval))
        self.assertTrue(Segment(135, 119, 90, 90).hits(oval))
        self.assertFalse(oval.touches(Box(134, 118, 138, 122)))
        self.assertTrue(oval.touches(Box(125, 99, 145, 110)))

    def test_nearby_logos_stay_on_their_side_of_the_baseline(self):
        diagonal = Segment(0, 250, 540, 110)
        marks = [mark("first", 210, 202), mark("second", 213, 194)]
        for p in place(marks, FRAME, diagonal=diagonal):
            value = diagonal.side(p.mark.x, p.mark.y)
            self.assertGreater(value * diagonal.side(*p.logo.center), 0)

    def test_cluster_avoids_reserved_area(self):
        marks = [mark("a", 200, 200), mark("b", 210, 200),
                 mark("c", 219, 205), mark("d", 204, 211)]
        self.check_cluster(marks, [Box(234, 178, 360, 230)])

    def test_coincident_points_fan_out(self):
        self.check_cluster([mark(key, 200, 200) for key in "abc"])

    def test_close_points_do_not_swap_apparent_leaders(self):
        self.check_cluster([mark("a", 200, 200), mark("b", 205, 200)])
