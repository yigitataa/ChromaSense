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


def _hint_field(gray, texture, seeds):
    """Return local hint colors and a mask with a finite, feathered boundary."""
    index = np.arange(gray.size, dtype=np.int32).reshape(gray.shape)
    start, end, costs = [], [], []
    # Diagonal paths avoid diamond-shaped patches on smooth surfaces.
    for a, b, step in (
        (np.s_[:-1, :], np.s_[1:, :], 1),
        (np.s_[:, :-1], np.s_[:, 1:], 1),
        (np.s_[:-1, :-1], np.s_[1:, 1:], 2**.5),
        (np.s_[:-1, 1:], np.s_[1:, :-1], 2**.5),
    ):
        start.append(index[a].ravel())
        end.append(index[b].ravel())
        costs.append((step + ((gray[a] - gray[b]) / 5)**2
                      + ((texture[a] - texture[b]) / 6)**2).ravel())
    graph = csr_matrix((np.concatenate(costs), (np.concatenate(start), np.concatenate(end))),
                       shape=(gray.size, gray.size))
    mix = np.zeros((*gray.shape, 2), dtype=np.float32)
    total = np.zeros_like(gray)
    influence = np.zeros_like(gray)
    # Costs include at least one unit per step on the 256 px model grid.
    # Even a completely flat surface must stop accepting color at a distance.
    radius = 48
    for (y, x), color in seeds.items():
        distance = dijkstra(graph, directed=False, indices=index[y, x], limit=radius)
        distance = distance.reshape(gray.shape).astype(np.float32)
        t = np.clip((radius - distance) / (radius - 10), 0, 1)
        weight = t*t*(3 - 2*t) * np.exp(-((gray-gray[y,x])/48)**2
                                        - ((texture-texture[y,x])/27)**2)
        # Nearby marks should dominate more distant marks of a different hue.
        vote = (weight / (1 + distance/10))**2
        mix += vote[..., None] * color
        total += vote
        influence = np.maximum(influence, weight)
    return mix / np.maximum(total[..., None], 1e-12), influence[..., None]


def _features(gray):
    gray = np.asarray(gray, dtype=np.float32)
    smooth = gaussian_filter(gray, .7)
    variance = gaussian_filter(gray**2, 2.5) - gaussian_filter(gray, 2.5)**2
    return smooth, np.sqrt(np.maximum(variance, 0))


def refine(gray, ab, seeds):
    """Full-strength target, independent of UI sliders. Inputs are never modified."""
    smooth, texture = _features(gray)
    colors = _consensus(smooth, texture, ab)
    if not seeds:
        return colors
    paint, mask = _hint_field(smooth, texture, seeds)
    return colors + .88 * mask * (paint - colors)


def localize(gray, automatic, hinted, seeds):
    """Gate both slider endpoints, including the network's global response."""
    base, target = automatic
    smooth, texture = _features(gray)
    paint, mask = _hint_field(smooth, texture, seeds)
    # Anchor the center to the chosen chroma so the model's 5x5 input
    # patch does not show as a square. With coherence off, fade out sooner.
    anchored = hinted + mask**4 * (paint - hinted)
    local = base + mask**2 * (anchored - base)
    guided = anchored + .88 * (paint - anchored)
    return local, target + mask * (guided - target)
