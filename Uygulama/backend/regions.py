"""Edge-aware processing of Lab chroma on the unpadded V2 grid."""
import numpy as np
from scipy.ndimage import gaussian_filter
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra


def _consensus(gray, texture, ab):
    # Give clearer predictions a little more weight, with a cap for outliers.
    magnitude = np.hypot(ab[..., 0], ab[..., 1])
    mass = 1 + np.minimum(magnitude, 30) / 12
    field = np.dstack((ab * mass[..., None], magnitude * mass, mass))
    # Each longer link inherits the strongest edge along its entire path.
    barriers = [np.abs(np.diff(gray, axis=axis)) for axis in (0, 1)]
    for step in (1, 2, 4, 8, 16):
        for axis in (0, 1):
            if gray.shape[axis] <= step:
                continue
            a = (slice(None, -step), slice(None)) if axis == 0 else (slice(None), slice(None, -step))
            b = (slice(step, None), slice(None)) if axis == 0 else (slice(None), slice(step, None))
            barrier = barriers[axis]
            cost = ((barrier / 17)**2 + ((gray[a] - gray[b]) / 30)**2
                    + ((texture[a] - texture[b]) / 15)**2
                    + np.sum(((ab[a] - ab[b]) / 22)**2, axis=-1))
            weight = (.36 * np.exp(-cost))[..., None]
            # Symmetric exchange keeps constant fields unchanged even at borders.
            flux = weight * (field[b] - field[a])
            field[a] += flux
            field[b] -= flux
            barriers[axis] = np.maximum(barrier[a], barrier[b])

    mean = field[..., :2] / field[..., 3:]
    strength = np.hypot(mean[..., 0], mean[..., 1])
    # Opposing hues cancel. Avoid amplifying weak noise or already vivid colors.
    agreement = strength / (field[..., 2] / field[..., 3] + 1e-5)
    gain = .25 * agreement**2 * np.clip((strength - 1) / 5, 0, 1) / (1 + (strength / 20)**2)
    return mean * (1 + gain[..., None])


def _paint(gray, texture, colors, seeds):
    """Spread a hint over short paths that avoid luminance and texture edges."""
    index = np.arange(gray.size, dtype=np.int32).reshape(gray.shape)
    start, end, costs = [], [], []
    for lines, light, detail in ((index, gray, texture), (index.T, gray.T, texture.T)):
        start.append(lines[:-1].ravel())
        end.append(lines[1:].ravel())
        costs.append((1 + (np.diff(light, axis=0) / 5)**2
                      + (np.diff(detail, axis=0) / 6)**2).ravel())
    graph = csr_matrix((np.concatenate(costs), (np.concatenate(start), np.concatenate(end))),
                       shape=(gray.size, gray.size))
    mix = np.zeros_like(colors)
    total = np.zeros_like(gray)
    influence = np.zeros_like(gray)
    for (y, x), color in seeds.items():
        distance = dijkstra(graph, directed=False, indices=index[y, x], limit=160)
        distance = distance.reshape(gray.shape).astype(np.float32)
        weight = np.exp(-(distance/65)**1.6 - ((gray-gray[y,x])/48)**2
                        - ((texture-texture[y,x])/27)**2)
        # Nearby marks should dominate more distant marks of a different hue.
        vote = (weight / (1 + distance/10))**2
        mix += vote[..., None] * color
        total += vote
        influence = np.maximum(influence, weight)
    target = mix / np.maximum(total[..., None], 1e-12)
    return colors + .88 * influence[..., None] * (target - colors)


def refine(gray, ab, seeds):
    """Full-strength target, independent of UI sliders. Inputs are never modified."""
    gray = np.asarray(gray, dtype=np.float32)
    smooth = gaussian_filter(gray, .7)
    variance = gaussian_filter(gray**2, 2.5) - gaussian_filter(gray, 2.5)**2
    texture = np.sqrt(np.maximum(variance, 0))
    colors = _consensus(smooth, texture, ab)
    return _paint(smooth, texture, colors, seeds) if seeds else colors
