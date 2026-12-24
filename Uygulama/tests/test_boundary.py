import io
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image

from backend import render
from backend.boundary import region_map
from backend.main import Hint, Options, process


class BoundaryTests(unittest.TestCase):
    def test_range(self):
        for value in (0, 36, float('nan')):
            with self.assertRaises(ValueError):
                Options(threshold=value)

    def test_disconnected_regions_and_color_votes(self):
        image = Image.new('RGB', (180, 100), '#FF942C')
        image.paste('#3377cc', (75, 0, 105, 100))
        hints = [Hint(x=.2, y=.5, color='#ff942c')]
        _, alpha = region_map(image, hints, 20)
        self.assertGreater(alpha[50, 60], .9)
        np.testing.assert_array_equal(alpha[:, 80:], 0)
        hints.append(Hint(x=.5, y=.5, color='#3377cc'))
        colors, alpha = region_map(image, hints, 20)
        self.assertGreater(colors[50, 36, 1], 30)
        self.assertLess(colors[50, 90, 1], -30)
        np.testing.assert_array_equal(alpha[:, 105:], 0)

    def test_thin_strands_stop_at_a_gap_and_preserve_other_hues(self):
        image = Image.new('RGB', (180, 100), '#4488c0')
        image.paste('#ff942c', (20, 20, 108, 80))
        image.paste('#d48c43', (108, 49, 118, 51))
        image.paste('#d48c43', (120, 49, 129, 51))
        image.paste('#4488c0', (70, 49, 73, 52))
        _, alpha = region_map(image, [Hint(x=.2, y=.5, color='#ff942c')], 20)
        self.assertGreater(alpha[50, 108:118].min(), .25)
        np.testing.assert_array_equal(alpha[:, 118:], 0)
        np.testing.assert_array_equal(alpha[49:52, 70:73], 0)

    def test_fox_fur_coverage_along_back(self):
        points = [(155, 237), (166, 249), (182, 286), (391, 296)]
        hints = [Hint(x=x/870, y=y/579, color='#ff942c') for x, y in points]
        with Image.open('frontend/public/examples/fox.jpg') as photo:
            _, alpha = region_map(photo, hints, 20)
        h, w = alpha.shape
        contour = [(347, 173), (360, 175), (374, 178), (395, 180), (400, 182),
                   (409, 183), (423, 183), (437, 183), (500, 184), (555, 203)]
        for x, y in contour:
            with self.subTest(x=x, y=y):
                self.assertGreater(alpha[int(y*h/579), int(x*w/870)], .55)
                self.assertEqual(alpha[int((y-18)*h/579), int(x*w/870)], 0)

    def test_extreme_colors_keep_brightness_and_roll_off(self):
        gray = np.arange(256, dtype=np.uint8)[None]
        rgb = np.repeat(gray[..., None], 3, axis=-1)
        light = render.v2.to_lab(rgb.astype(np.float32) / 255)[..., :1]
        base = np.zeros((1, 256, 2), np.float32)
        for ab in ([35, 65], [-140, 170], [135, -190]):
            shift = render.tf.constant(base + np.array(ab, np.float32))
            result = render._natural_rgb(light, base, shift)
            y = render.v2.to_lab(result).numpy()[..., :1]
            np.testing.assert_allclose(y, light.numpy(), atol=.001)
            chroma = np.ptp(result[0], axis=-1)
            self.assertLess(max(chroma[10], chroma[245]), chroma[125] * .4)

    def test_fox_boundaries_threshold_and_export(self):
        raw = Path('frontend/public/examples/fox.jpg').read_bytes()
        source = process(raw, Options(mode='source')).body
        points = [(257,152), (196,234), (451,235), (243,331), (375,318),
                  (595,317), (279,405), (365,395), (569,417)]
        hints = [dict(x=(x-13)/870, y=(y-9)/579, color='#FF942C') for x,y in points]

        def pixels(data, **opts):
            return np.array(Image.open(io.BytesIO(process(data, Options(coherence=.6, **opts)).body)))

        render._cache.clear()
        with patch.object(render.v2, 'predict_ab', wraps=render.v2.predict_ab) as predict:
            plain = pixels(source)
            for data in (raw, source):
                result = pixels(data, hints=hints, threshold=20)
                change = np.any(result != plain, axis=-1)
                self.assertFalse(change[:120].any())  # sky
                self.assertFalse(change[130:188, 390:461].any())  # between ears
                self.assertFalse(change[262:324, 782:970].any())  # above back
                self.assertFalse(change[802:894, 610:637].any())  # between legs
                self.assertGreater(change[410:610, 700:995].mean(), .90)
                original_gray = np.asarray(Image.open(io.BytesIO(source))).astype(int)
                restored = np.asarray(render.luminance(Image.fromarray(result))).astype(int)
                self.assertLessEqual(np.max(abs(restored-original_gray)[change]), 1)
            narrow = pixels(raw, hints=hints, threshold=10)
            wide = pixels(raw, hints=hints, threshold=24)
            self.assertLess(np.mean(narrow != plain), np.mean(wide != plain))
            exported = pixels(raw, hints=hints, threshold=20, mode='export')
            self.assertEqual(exported.shape, (1278, 1920, 3))
            np.testing.assert_array_equal(exported[:130], pixels(raw, mode='export')[:130])
            self.assertEqual(predict.call_count, 2)
