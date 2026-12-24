"""Thresholded, seed-connected hint masks on the same scale as the error map."""
import numpy as np
from PIL import Image
from scipy.ndimage import (binary_dilation, binary_fill_holes, binary_propagation,
                           distance_transform_edt, gaussian_filter, label, maximum_filter,
                           minimum_filter)
from skimage.color import deltaE_ciede2000, rgb2lab

MAP_SIZE = 800


def _connected(score, seeds, threshold, edges):
    # A low error on the other side of an edge does not make it part of the object.
    allowed = (score <= threshold) & ~edges
    allowed[seeds] = True
    inside = binary_propagation(seeds, mask=allowed)
    # Feather inwards only. Blurring a binary mask alone would tint the background.
    weight = np.clip((threshold - score) / max(2, threshold * .55), 0, 1)
    weight[seeds] = 1
    feather = np.clip((gaussian_filter(inside.astype(np.float32), 4) - .4) / .6, 0, 1) * inside
    weight = gaussian_filter(inside * weight, 2) * feather
    weight[seeds] = 1
    return weight


def _span(channel):
    smooth = gaussian_filter(channel, 1.2)
    return maximum_filter(smooth, 5) - minimum_filter(smooth, 5)


def _recover_detail(weight, lab, ab, score, threshold, light_span):
    """Recover the subject side of an edge without crossing the background."""
    # Edge detection and inward feathering remove fine strands on both sides
    # of a contour. Less saturated shades can still share the selected hue.
    chroma = np.linalg.norm(ab)
    if chroma < 5:
        return weight
    a, b = lab[..., 1], lab[..., 2]
    projection = (a * ab[0] + b * ab[1]) / chroma
    alignment = projection / np.maximum(np.hypot(a, b), 1)
    same_hue = np.clip((alignment - .76) / .2, 0, 1)
    opacity = np.clip(projection / min(chroma, 23), 0, 1)
    tolerance = np.clip((1.4 * threshold - score) / (.4 * threshold), 0, 1)
    confidence = same_hue * opacity * tolerance
    # Preserve high-contrast markings inside the subject.
    confidence *= np.clip((48 - light_span) / 18, 0, 1)
    # Require a continuous path from the selected component. An isolated
    # patch across even a one-pixel gap must keep its original prediction.
    core = weight > .25
    reached = binary_dilation(core, iterations=24, mask=confidence > 0)
    fade = np.clip((24 - distance_transform_edt(~core).astype(np.float32)) / 16, 0, 1)
    detail = gaussian_filter(confidence * reached * fade, .9)
    return np.maximum(weight, detail * reached)


def _even_coverage(weight, light_span, score, threshold):
    # Use surrounding coverage to fill fine texture gaps, keeping the exterior
    # and dissimilar enclosed patches (e.g. a different color) untouched.
    selected = weight > 0
    inside = selected | (binary_fill_holes(selected) & (score < 1.55 * threshold))
    neighbors = gaussian_filter(weight, 10)
    fill = np.clip((neighbors - .33) / .42, 0, 1)
    return np.maximum(weight, fill * inside * np.clip((34 - light_span) / 15, 0, 1))


def _recover_texture(weight, score, threshold, edges, interior):
    # Estimate the interior of a textured surface: the local contrast window
    # also sees texture a few pixels outside the silhouette.
    detail = np.clip((interior - 5) / 5, 0, 1)
    similar = np.clip((threshold * 1.45 - score) / (.6 * threshold), 0, 1)
    core = weight > .4
    candidates = (detail > 0) & (similar > 0) & ~edges
    reached = binary_dilation(core, iterations=14, mask=candidates)
    fade = np.clip(gaussian_filter(core.astype(np.float32), 8) * 4, 0, 1)
    fill = gaussian_filter(reached * similar, 1.2) * fade
    return np.maximum(weight, fill * reached) * detail


def _gray_score(light, texture, y, x):
    # On monochrome inputs distinguish textured surfaces from smooth backgrounds.
    tone = abs(light - light[y, x])
    detail = abs(np.log1p(texture) - np.log1p(texture[y, x]))
    contrast = abs(np.clip((texture - .25) / .48, 0, 1) -
                   np.clip((texture[y, x] - .25) / .48, 0, 1))
    return np.hypot(tone, 5 * detail + 40 * contrast)


def region_map(source, hints, threshold):
    """Return desired Lab chroma and strength. Source colors only constrain the mask."""
    thumb = source.copy()
    thumb.thumbnail((MAP_SIZE, MAP_SIZE), Image.Resampling.LANCZOS)
    w, h = thumb.size
    if thumb.mode == 'L':
        gray = np.asarray(thumb, np.float32)
        light = gaussian_filter(gray, 1.5) * (100 / 255)
        texture = np.sqrt(gaussian_filter((gray - gaussian_filter(gray, 1.05))**2, 1.8))
        texture = gaussian_filter(texture, 1.5)
        # Ignore tiny low-texture holes surrounded by detail.
        flat, _ = label(texture <= .65)
        sizes = np.bincount(flat.ravel())
        interior = distance_transform_edt((flat == 0) | (sizes[flat] < 50)).astype(np.float32)
        light_span = _span(light)
        edges = light_span > 21
    else:
        lab = rgb2lab(np.asarray(thumb, np.float32) / 255)
        light = lab[..., 0]
        light_span = _span(light)
        edges = (light_span > 38) | (np.hypot(_span(lab[..., 1]), _span(lab[..., 2])) > 23)

    # Same-color clicks share a color difference map. Separate colors vote only
    # within their own connected regions, with closer clicks taking priority.
    groups = {}
    for p in hints:
        point = (int(p.y*h), int(p.x*w))
        key = (p.color.lower(), point if thumb.mode == 'L' else None)
        groups.setdefault(key, []).append(point)

    total = np.zeros((h, w), np.float32)
    mix = np.zeros((h, w, 2), np.float32)
    alpha = np.zeros_like(total)
    for (color, _), points in groups.items():
        rgb = np.frombuffer(bytes.fromhex(color[1:]), np.uint8).astype(np.float32) / 255
        ab = rgb2lab(rgb[None])[0, 1:]
        seeds = np.zeros_like(total, bool)
        for point in points:
            seeds[point] = True
        if thumb.mode == 'L':
            score = _gray_score(light, texture, *points[0])
        else:
            # Predict the error of this paint at the original lightness. Never use
            # the final heatmap as input: that would make each edit depend on the last.
            proposal = lab.copy()
            proposal[..., 1:] = ab
            score = deltaE_ciede2000(lab, proposal)
        weight = _connected(score, seeds, threshold, edges)
        if thumb.mode != 'L':
            weight = _recover_detail(weight, lab, ab, score, threshold, light_span)
        elif texture[points[0]] > .55:
            weight = _recover_texture(weight, score, threshold, edges, interior)
        if len(points) == 1:
            y, x = points[0]
            rows, cols = np.ogrid[:h, :w]
            distance = np.hypot(rows-y, cols-x).astype(np.float32)
        else:
            distance = distance_transform_edt(~seeds).astype(np.float32)
        # For a deliberate recoloring (e.g. a blue mark on a red surface),
        # compare to the local source tone instead of rejecting the mark.
        for y, x in points:
            if thumb.mode != 'L' and score[y, x] > min(24, threshold):
                difference = deltaE_ciede2000(lab, lab[y:y+1, x:x+1])
                single = np.zeros_like(seeds)
                single[y, x] = True
                local = _connected(difference, single, threshold*.75, edges)
                weight = np.maximum(weight, local)
        weight = _even_coverage(weight, light_span, score, threshold)
        if thumb.mode == 'L' or np.mean(weight > 0) > .65:
            # On an indistinct surface fall back to a bounded neighborhood.
            weight *= np.clip((.40 * max(h, w) - distance) / (.2 * max(h, w)), 0, 1)
        weight[seeds] = 1
        vote = weight / (1 + distance**2)
        total += vote
        mix += vote[..., None] * ab
        alpha = np.maximum(alpha, weight)
    return mix / np.maximum(total[..., None], 1e-12), alpha
