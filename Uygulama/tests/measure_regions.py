"""Run from the project directory with python -m tests.measure_regions."""
from pathlib import Path

import numpy as np
from scipy.ndimage import uniform_filter
from skimage.color import rgb2lab

from backend.main import Options, heatmap, open_rgb
from backend.render import _predict, colorize, luminance, small


def local_scatter(ab, flat):
    window = (7, 7, 1)
    variance = uniform_filter(ab**2, window) - uniform_filter(ab, window)**2
    return np.sqrt(np.maximum(variance.sum(axis=2), 0))[flat].mean()


def measure(path):
    rgb = open_rgb(path.read_bytes())
    gray = small(luminance(rgb))
    base, target = _predict(gray, Options())
    light = np.asarray(gray.resize((base.shape[1], base.shape[0])), np.float32)
    flat = uniform_filter(light**2, 7) - uniform_filter(light, 7)**2 < 6**2
    rows = []
    for value in (0, .6):
        output = colorize(gray, Options(coherence=value))
        ab = rgb2lab(np.asarray(output.resize((360, 240))))[..., 1:]
        chroma = np.mean(np.hypot(ab[..., 0], ab[..., 1]))
        scatter = local_scatter(base + value * (target - base), flat)
        rows.append((scatter, chroma, heatmap(rgb, output)[1]))
    return np.array(rows)


if __name__ == '__main__':
    print('Model C · %100 doygunluk · ipucu yok · uyum %0 ve %60')
    print('Sütunlar  |  Yerel değişim  |  C*  |  ΔE00')
    samples = []
    for path in sorted(Path('frontend/public/examples').glob('*.jpg')):
        samples.append(measure(path))
        print(path.stem, samples[-1].round(3).tolist())
    print('Ortalama', np.mean(samples, axis=0).round(3))
