import unittest

from app.matching import hungarian, match_palette


class HungarianTest(unittest.TestCase):
    def test_simple_swap(self):
        # diagonal costs 1+1=2, the swap costs 2+2=4
        self.assertEqual(hungarian([[1, 2], [2, 1]]), [0, 1])

    def test_rectangular(self):
        # rows <= cols; best is row0->1 (2), row1->0 (2) = 4
        self.assertEqual(hungarian([[1, 2, 3], [2, 4, 6]]), [1, 0])

    def test_single_row(self):
        self.assertEqual(hungarian([[5, 1, 9]]), [1])

    def test_empty(self):
        self.assertEqual(hungarian([]), [])

    def test_identity(self):
        self.assertEqual(hungarian([[0, 5, 5], [5, 0, 5], [5, 5, 0]]), [0, 1, 2])


class MatchPaletteTest(unittest.TestCase):
    def test_exact_match(self):
        result = match_palette(["#FF0000", "#00FF00"], ["#FF0000", "#00FF00"])
        self.assertIsNotNone(result)
        self.assertLess(result["avg_delta_e"], 1.0)
        self.assertLess(result["max_delta_e"], 1.0)

    def test_swapped_colors_still_match(self):
        result = match_palette(["#FF0000", "#00FF00"], ["#00FF00", "#FF0000"])
        self.assertLess(result["avg_delta_e"], 1.0)

    def test_too_many_colors_is_none(self):
        self.assertIsNone(match_palette(["#FF0000"], ["#FF0000", "#00FF00"]))

    def test_empty(self):
        self.assertIsNone(match_palette([], ["#FF0000"]))
        self.assertIsNone(match_palette(["#FF0000"], []))

    def test_uses_best_subsets(self):
        # model needs red + blue; spools are red, green, blue -> red/blue chosen
        result = match_palette(["#FF0000", "#00FF00", "#0000FF"], ["#FF0000", "#0000FF"])
        self.assertIsNotNone(result)
        self.assertLess(result["avg_delta_e"], 1.0)
        used = {m["spool_color"] for m in result["mapping"]}
        self.assertEqual(used, {"#FF0000", "#0000FF"})

    def test_mapping_sorted_by_delta(self):
        result = match_palette(["#FF0000", "#EEEEEE"], ["#FF0000", "#000000"])
        deltas = [m["delta_e"] for m in result["mapping"]]
        self.assertEqual(deltas, sorted(deltas, reverse=True))


if __name__ == "__main__":
    unittest.main()
