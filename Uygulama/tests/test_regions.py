import io
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

from backend import render
from backend.main import Options, process
from backend.regions import localize, refine


class RegionTests(unittest.TestCase):
    def test_global_model_response_stops_at_edges_and_on_flat_areas(self):
        gray = np.full((96, 192), 150, np.float32)
        gray[:, 47:49] = 20
        base = np.full((*gray.shape, 2), 5, np.float32)
        automatic = base, base + 2
        hinted = np.full_like(base, 40)
        seeds = {(48, 36): [40, 0], (48, 140): [-40, 0]}
        for result, original in zip(localize(gray, automatic, hinted, seeds), automatic):
            np.testing.assert_array_equal(result[:, 49:90], original[:, 49:90])
            np.testing.assert_array_equal(result[48, 36], [40, 0])
            np.testing.assert_array_equal(result[48, 140], [-40, 0])

    def test_fox_orange_hint_is_local_even_with_coherence_off(self):
        render._cache.clear()
        with Image.open('frontend/public/examples/fox.jpg') as photo:
            gray = render.luminance(photo.resize((640, 426)))
        mark = dict(x=404/867, y=274/578, color='#FF942C')
        y, x = int(mark['y'] * gray.height), int(mark['x'] * gray.width)
        for coherence in (0, .6, 1):
            with self.subTest(coherence=coherence):
                edited = np.asarray(render.colorize(gray, Options(coherence=coherence, hints=[mark])))
                plain = np.asarray(render.colorize(gray, Options(coherence=coherence)))
                np.testing.assert_array_equal(edited[:100], plain[:100])
                np.testing.assert_array_equal(edited[:, :150], plain[:, :150])
                np.testing.assert_array_equal(edited[:, 450:], plain[:, 450:])
                self.assertGreater(int(edited[y, x, 0]) - int(edited[y, x, 2]), 140)
                self.assertLess(np.any(edited != plain, axis=-1).mean(), .15)

    def test_consistent_hue_strengthens_and_variance_falls(self):
        gray = np.full((64, 96), 120, np.float32)
        noise = np.random.default_rng(22).normal(0, 2, (*gray.shape, 2))
        ab = (noise + [10, -6]).astype(np.float32)
        result = refine(gray, ab, {})
        self.assertLess(result.std(axis=(0, 1)).max(), .5)
        self.assertGreater(np.linalg.norm(result.mean(axis=(0, 1))), np.linalg.norm(ab.mean(axis=(0, 1))))

    def test_dark_line_separates_identical_gray_areas(self):
        gray = np.full((64, 96), 150, np.float32)
        gray[:, 47:49] = 20
        ab = np.zeros((*gray.shape, 2), np.float32)
        result = refine(gray, ab, {(32, 23): np.array([30, -40])})
        self.assertLess(result[32, 38, 1], -25)
        np.testing.assert_array_equal(result[:, 49:], 0)
        ab[:, :47] = [20, -5]
        auto = refine(gray, ab, {})
        self.assertLess(np.abs(auto[:, 49:]).max(), 1e-4)

    def test_opposing_marks_and_narrow_crops(self):
        for shape in [(1, 1), (50, 1), (1, 90), (64, 64)]:
            gray = np.full(shape, 110, np.float32)
            ab = np.zeros((*shape, 2), np.float32)
            np.testing.assert_array_equal(refine(gray, ab, {}), 0)
            seeds = {(0, 0): np.array([40, 0]), (shape[0]-1, shape[1]-1): np.array([-40, 0])}
            result = refine(gray, ab, seeds)
            self.assertTrue(np.isfinite(result).all())
            self.assertLess(result[-1, -1, 0], -30)
            if gray.size > 1:
                self.assertGreater(result[0, 0, 0], 30)

    def test_api_range(self):
        for value in [-.01, 1.01, float('nan')]:
            with self.assertRaises(ValueError):
                Options(coherence=value)

    def test_reuse_and_export(self):
        render._cache.clear()
        image = Image.open('frontend/public/examples/boat.jpg').resize((640, 400))
        data = io.BytesIO()
        image.save(data, 'PNG')
        opts = dict(key='C', coherence=.6)
        with patch.object(render.v2, 'predict_ab', wraps=render.v2.predict_ab) as predict:
            source = process(data.getvalue(), Options(mode='source'))
            base = process(source.body, Options(coherence=0))
            result = process(source.body, Options(**opts))
            exported = process(data.getvalue(), Options(**opts, mode='export'))
            self.assertNotEqual(base.body, result.body)
            self.assertEqual(result.body, exported.body)
            process(source.body, Options(saturation=1.2, **opts))
            self.assertEqual(predict.call_count, 1)
            opts['hints'] = [dict(x=.45, y=.85, color='#1d76dd')]
            changed = process(source.body, Options(**opts))
            self.assertNotEqual(changed.body, result.body)
            self.assertEqual(predict.call_count, 2)
            self.assertEqual(changed.body, process(data.getvalue(), Options(**opts, mode='export')).body)
            for k in 'AB':
                opts['key'] = k
                self.assertNotEqual(process(source.body, Options(**opts)).body, changed.body)
            self.assertEqual(predict.call_count, 4)
            self.assertEqual(len(render._cache), 3)
