import unittest

import numpy as np

from app.color import (
    ciede2000,
    delta_e_hex,
    extract_palette,
    hex_to_lab,
    hex_to_rgb,
    lab_to_hex,
    rgb_to_hex,
    rgb_to_lab,
    unique_colors,
)


class Ciede2000Test(unittest.TestCase):
    # Sharma, Wu, Dalal (2005) test data
    CASES = [
        ((50.0, 2.6772, -79.7751), (50.0, 0.0, -82.7485), 2.0425),
        ((50.0, 3.1571, -77.2803), (50.0, 0.0, -82.7485), 2.8615),
        ((50.0, 2.8361, -74.0200), (50.0, 0.0, -82.7485), 3.4412),
        ((50.0, -0.001, 2.49), (50.0, 0.0009, -2.49), 4.8045),
        ((50.0, 2.5, 0.0), (50.0, 0.0, -2.5), 4.3065),
        ((50.0, 2.5, 0.0), (73.0, 25.0, -18.0), 27.1492),
        ((50.0, 2.5, 0.0), (61.0, -5.0, 29.0), 22.8977),
        ((50.0, 2.5, 0.0), (56.0, -27.0, -3.0), 31.9030),
        ((50.0, 2.5, 0.0), (58.0, 24.0, 15.0), 19.4535),
        ((60.2574, -34.0099, 36.2677), (60.4626, -34.1751, 39.4387), 1.2644),
        ((63.0109, -31.0961, -5.8663), (62.8187, -29.7946, -4.0864), 1.2630),
        ((61.2901, 3.7196, -5.3901), (61.4292, 2.2480, -4.9620), 1.8731),
        ((2.0776, 0.0795, -1.1350), (0.9033, -0.0636, -0.5514), 0.9082),
    ]

    def test_reference_pairs(self):
        for lab1, lab2, expected in self.CASES:
            with self.subTest(lab1=lab1, lab2=lab2):
                self.assertAlmostEqual(ciede2000(lab1, lab2), expected, places=3)
                self.assertAlmostEqual(ciede2000(lab2, lab1), expected, places=3)

    def test_identical_colors_are_zero(self):
        self.assertAlmostEqual(ciede2000((50, 10, -10), (50, 10, -10)), 0.0, places=6)


class ColorConversionTest(unittest.TestCase):
    def test_hex_roundtrip(self):
        for value in ["#FF6B2C", "#000000", "#FFFFFF", "#12AB7F"]:
            self.assertEqual(rgb_to_hex(hex_to_rgb(value)), value)

    def test_lab_roundtrip(self):
        for value in ["#FF6B2C", "#0000FF", "#00FF00", "#808080"]:
            lab = hex_to_lab(value)
            back = lab_to_hex(lab)
            self.assertEqual(back, value)

    def test_white_is_100_lightness(self):
        l, a, b = hex_to_lab("#FFFFFF")
        self.assertAlmostEqual(l, 100.0, places=1)
        self.assertAlmostEqual(a, 0.0, places=1)
        self.assertAlmostEqual(b, 0.0, places=1)

    def test_black(self):
        l, _, _ = hex_to_lab("#000000")
        self.assertAlmostEqual(l, 0.0, places=3)


class PaletteTest(unittest.TestCase):
    def _image(self, colors, size=60):
        blocks = []
        per = size // len(colors)
        for color in colors:
            block = np.tile(np.array(hex_to_rgb(color), dtype=np.uint8), (size, per, 1))
            blocks.append(block)
        return np.concatenate(blocks, axis=1)

    def test_three_color_palette(self):
        img = self._image(["#E53935", "#1E88E5", "#43A047"])
        palette = extract_palette(img, max_colors=8)
        self.assertEqual(len(palette), 3)
        found = sorted(p["hex"] for p in palette)
        expected = sorted(["#E53935", "#1E88E5", "#43A047"])
        for got, want in zip(found, expected):
            self.assertLess(delta_e_hex(got, want), 6.0)

    def test_single_color(self):
        img = self._image(["#123456"])
        palette = extract_palette(img, max_colors=5)
        self.assertEqual(len(palette), 1)
        self.assertLess(delta_e_hex(palette[0]["hex"], "#123456"), 6.0)


class UniqueColorTest(unittest.TestCase):
    def test_merges_near_duplicates(self):
        colors = unique_colors(["#FF0000", "#FE0000", "#0000FF"])
        self.assertEqual(len(colors), 2)

    def test_ignores_invalid(self):
        self.assertEqual(unique_colors(["nope", "#00FF00"]), ["#00FF00"])


class SrgbTest(unittest.TestCase):
    def test_rgb_to_lab_type(self):
        lab = rgb_to_lab((255, 0, 0))
        self.assertEqual(len(lab), 3)


if __name__ == "__main__":
    unittest.main()


class NormalizeHexTest(unittest.TestCase):
    def test_variants(self):
        from app.color import normalize_hex

        for value in ["#ff0000", "ff0000", "#FF0000AA", "0xFF0000", "#f00"]:
            self.assertEqual(normalize_hex(value), "#FF0000")

    def test_invalid(self):
        from app.color import normalize_hex

        for value in ["", "zzzzzz", "#12345"]:
            with self.assertRaises(ValueError):
                normalize_hex(value)
