"""Apply the V2 model on a fixed preview grid, restoring luminance at output size."""
from collections import OrderedDict
from dataclasses import dataclass
from hashlib import blake2b

import numpy as np
from PIL import Image

from .bundle import inference as v2
from .boundary import region_map
from .regions import localize, refine


@dataclass
class _Grids:
    automatic: tuple[np.ndarray, np.ndarray]
    edit: tuple = ()
    raw: np.ndarray | None = None
    localized: tuple[np.ndarray, np.ndarray] | None = None


# Keep the automatic result and latest edit for each of three model/image pairs.
_cache = OrderedDict()

PREVIEW = 1728
tf = v2.tf
SRGB = np.arange(256, dtype=np.float32) / 255.
LINEAR = np.where(SRGB <= .04045, SRGB/12.92, ((SRGB+.055)/1.055)**2.4)


def luminance(image):
    """Convert to an 8-bit neutral sRGB photo with the same D65 luminance."""
    if image.mode == 'L':
        return image
    gray = Image.new('L', image.size)
    for top in range(0, image.height, 256):
        tile = np.asarray(image.crop((0, top, image.width, min(top+256, image.height))))
        y = (LINEAR[tile[..., 0]] * .2126729 + LINEAR[tile[..., 1]] * .7151522 +
             LINEAR[tile[..., 2]] * .0721750)
        encoded = np.where(y <= .0031308, y*12.92, 1.055*y**(1/2.4)-.055)
        gray.paste(Image.fromarray(np.rint(encoded*255).astype(np.uint8)), (0,top))
    return gray


def small(gray):
    if max(gray.size) <= PREVIEW:
        return gray
    thumb = gray.copy()
    thumb.thumbnail((PREVIEW,PREVIEW), Image.Resampling.LANCZOS)
    return thumb


def _infer(preview, opts, need_reference):
    model, cfg = v2.load(opts.key)
    size = cfg['size']
    rgb = tf.convert_to_tensor(np.asarray(preview.convert('RGB')), tf.float32)/255.
    packed, rect = v2.box(rgb, size)
    y,x,nh,nw = map(int, rect)
    g = v2.gray(v2.to_lab(packed[...,:3])[...,:1])
    marks = np.zeros((size,size,3), np.float32)
    seeds = {}
    for p in opts.hints:
        color = np.frombuffer(bytes.fromhex(p.color[1:]), dtype=np.uint8).astype(np.float32)/255.
        ab = v2.to_lab(color[None,:]).numpy()[0,1:]/128.
        u,v = int(p.x*preview.width),int(p.y*preview.height)
        i = x+min(nw-1,int((u+.5)*nw/preview.width))
        j = y+min(nh-1,int((v+.5)*nh/preview.height))
        seeds[j-y, i-x] = ab * 128.
        marks[max(y,j-2):min(y+nh,j+3),max(x,i-2):min(x+nw,i+3)] = [*ab,1.]
    # A first request can already contain marks (e.g. switching models).
    # Compute its unmarked reference in the same batch and reuse it on edits.
    if seeds and need_reference:
        batch = tf.stack([g, g])
        hints = tf.stack([np.zeros_like(marks), marks])
    else:
        batch, hints = g[None], tf.constant(marks[None])
    prediction = v2.predict_ab(model, batch, hints, cfg['flip'])
    ab = prediction[:,y:y+nh,x:x+nw].numpy()
    gray = g[y:y+nh,x:x+nw,0].numpy()
    return gray, ab, seeds


def _predict(preview, opts):
    key = (opts.key, preview.size, blake2b(preview.tobytes(), digest_size=16).digest())
    edit = tuple((p.x, p.y, p.color) for p in opts.hints)
    grids = _cache.get(key)
    if grids is None or (edit and edit != grids.edit):
        gray, ab, seeds = _infer(preview, opts, need_reference=grids is None)
        if grids is None:
            grids = _Grids((ab[0], refine(gray, ab[0], {})))
            _cache[key] = grids
            if len(_cache) > 3:
                _cache.popitem(last=False)
        if seeds:
            grids.localized = localize(gray, grids.automatic, ab[-1], seeds)
            grids.edit, grids.raw = edit, ab[-1]
    _cache.move_to_end(key)
    if not edit:
        return grids.automatic
    if opts.coherence is None and opts.threshold is None:
        return grids.raw, grids.raw
    return grids.localized


def _planes(ab, size):
    return [Image.fromarray(ab[..., i]).resize(size, Image.Resampling.BILINEAR) for i in (0, 1)]


def _interpolate(preview, opts):
    base, target = _predict(preview, opts)
    return base if not opts.coherence else base + opts.coherence * (target - base)


def _natural_rgb(light, colors, shift):
    """Tint midtones most and keep the original luminance, even out of gamut."""
    level = tf.clip_by_value(light / 100., 0., 1.)
    tone = 4 * level * (1 - level)
    a, b = tf.unstack(colors + shift * tone**1.35, axis=-1)
    y = (light[..., 0] + 16) / 116
    xyz = v2.invf(tf.stack([y + a/500, y, y - b/200], -1)) * v2.D65
    linear = tf.linalg.matmul(xyz, v2.INV, transpose_b=True)
    # Move out-of-gamut colors toward neutral at fixed Y instead of clipping
    # individual channels. Unselected pixels retain the original V2 conversion.
    neutral = xyz[..., 1:2]
    low = tf.reduce_min(linear, axis=-1, keepdims=True)
    high = tf.reduce_max(linear, axis=-1, keepdims=True)
    scale = tf.minimum(neutral / tf.maximum(neutral - low, 1e-7),
                       (1 - neutral) / tf.maximum(high - neutral, 1e-7))
    adjust = (scale < 1) & tf.reduce_any(shift != 0, axis=-1, keepdims=True)
    safe = tf.where(adjust, neutral + scale * (linear - neutral), linear)
    return tf.clip_by_value(v2.gamma(safe), 0., 1.).numpy()


def colorize(gray, opts, reference=None):
    preview = small(gray)
    ab = _interpolate(preview, opts)
    correction = None
    if opts.threshold is not None and opts.hints:
        auto = _interpolate(preview, opts.model_copy(update={'hints': []}))
        paint, alpha = region_map(reference if reference is not None else preview,
                                  opts.hints, opts.threshold)
        size = alpha.shape[::-1]
        local = np.stack([np.asarray(p) for p in _planes(ab, size)], axis=-1)
        original = np.stack([np.asarray(p) for p in _planes(auto, size)], axis=-1)
        # Treat the swatch as a direction, retaining the automatic model's
        # variation. Compress very vivid chroma before the saturation slider.
        strength = .40 + .30 * (opts.coherence or 0)
        shift = strength * (paint - original) + .14 * (local - original)
        magnitude = np.linalg.norm(shift, axis=-1, keepdims=True) / 65
        shift *= np.tanh(magnitude) / np.maximum(magnitude, 1e-6)
        change = shift * (alpha[..., None] * opts.saturation)
        # The high-resolution mask is applied after the model grid is enlarged.
        # Keep the automatic pixels outside the selected component bit-exact.
        if not np.isfinite(change).all():
            raise FloatingPointError('Invalid hint correction.')
        correction = [Image.fromarray(change[..., i]) for i in (0, 1)]
        support = Image.fromarray(alpha > 0)
        ab = auto
    ab = ab * opts.saturation
    if not np.isfinite(ab).all():
        raise FloatingPointError('Model returned a non-finite color.')
    planes = _planes(ab, gray.size)
    out = Image.new('RGB',gray.size)
    for top in range(0,gray.height,256):
        r = (0,top,gray.width,min(top+256,gray.height))
        mono = np.asarray(gray.crop(r).convert('RGB'))
        light = v2.to_lab(tf.cast(mono,tf.float32)/255.)[...,:1]
        colors = np.stack([np.asarray(a.crop(r)) for a in planes],axis=-1)
        if correction:
            scale = correction[0].height / gray.height
            box = (0, top*scale, correction[0].width, min(correction[0].height, r[3]*scale))
            size = (gray.width, r[3]-top)
            shift = np.stack([np.asarray(channel.resize(size, Image.Resampling.BILINEAR, box=box))
                              for channel in correction], -1)
            # Smooth the correction for large exports without interpolating
            # across the exterior of a selected region.
            shift *= np.asarray(support.resize(size, Image.Resampling.NEAREST, box=box))[..., None]
            pixels = _natural_rgb(light, colors, tf.convert_to_tensor(shift))
        else:
            pixels = v2.to_rgb(tf.concat([light,colors],-1)).numpy()
        out.paste(Image.fromarray(np.rint(pixels*255).astype(np.uint8)),(0,top))
    return out
