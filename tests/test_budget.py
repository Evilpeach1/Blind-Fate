"""边界值计数，包括容器节点及直接标量。"""

from unittest import TestCase

from blind_fate.values import Invalid, immutable

from .test_values import Point


class Budget(TestCase):
    def test_nested_value_limits(self):
        for leaf in ((), 0, Point(1, 2)):
            n = 15 if type(leaf) is Point else 16
            tree = leaf
            for _ in range(n):
                tree = (tree,)
            immutable(tree)
            with self.assertRaises(Invalid):
                immutable((tree,))

    def test_root_and_repeated_record_slots_count(self):
        x = Point(1, 2)
        immutable((x,) * 1365)
        with self.assertRaises(Invalid):
            immutable((x,) * 1365 + (0,))

    def test_nested_bad_scalar(self):
        for bad in (2**129, "z" * 1025, bytearray(b"x"), float("nan")):
            with self.assertRaises(Invalid):
                immutable((Point(1, bad),))
