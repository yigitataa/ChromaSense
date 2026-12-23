"""Apply the V2 model on a fixed preview grid, restoring luminance at output size."""
from collections import OrderedDict
from hashlib import blake2b

import numpy as np
from PIL import Image

from .bundle import inference as v2
from .regions import refine

# Access is serialized by the API queue. Keep only three small model grids in RAM.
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


def _predict(preview, opts):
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
    prediction = v2.predict_ab(model,g[None],tf.constant(marks[None]),cfg['flip'])
    base = prediction[0,y:y+nh,x:x+nw].numpy()
    target = refine(g[y:y+nh,x:x+nw,0].numpy(), base, seeds)
    return base, target


def colorize(gray, opts):
    preview = small(gray)
    key = (opts.key, preview.size, blake2b(preview.tobytes(), digest_size=16).digest(),
           tuple((p.x, p.y, p.color) for p in opts.hints))
    if key not in _cache:
        _cache[key] = _predict(preview, opts)
        if len(_cache) > 3:
            _cache.popitem(last=False)
    _cache.move_to_end(key)
    base, target = _cache[key]
    ab = base if not opts.coherence else base + opts.coherence * (target - base)
    ab = ab * opts.saturation
    if not np.isfinite(ab).all():
        raise FloatingPointError('Model returned a non-finite color.')
    planes = [Image.fromarray(ab[...,i]).resize(gray.size, Image.Resampling.BILINEAR) for i in (0,1)]
    out = Image.new('RGB',gray.size)
    for top in range(0,gray.height,256):
        r = (0,top,gray.width,min(top+256,gray.height))
        mono = np.asarray(gray.crop(r).convert('RGB'))
        light = v2.to_lab(tf.cast(mono,tf.float32)/255.)[...,:1]
        colors = np.stack([np.asarray(a.crop(r)) for a in planes],axis=-1)
        pixels = v2.to_rgb(tf.concat([light,colors],-1)).numpy()
        out.paste(Image.fromarray(np.rint(pixels*255).astype(np.uint8)),(0,top))
    return out
