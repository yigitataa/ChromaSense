"""ChromaSense V2 · loopback-only image processing. No photo storage."""
from __future__ import annotations

import asyncio
import csv
import hashlib
import io
import json
import logging
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

import numpy as np
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.staticfiles import StaticFiles
from PIL import Image, UnidentifiedImageError
from pillow_heif import register_heif_opener
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from skimage.color import deltaE_ciede2000
from starlette.requests import ClientDisconnect
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .bundle import inference as engine
from .boundary import MAP_SIZE
from .render import colorize, luminance, small

register_heif_opener()
ROOT = Path(__file__).resolve().parent
BUNDLE = ROOT / "bundle"
LIMIT = 35 * 1024 * 1024
PIXELS = 50_000_000
KEYS = ("A", "B", "C")
NAME = "chromasense-v2"
log = logging.getLogger("uvicorn.error")


def read_json(path):
    return json.loads((BUNDLE / path).read_text())


def entries(filename):
    with (BUNDLE / "metrics" / filename).open(encoding="utf8") as handle:
        return list(csv.DictReader(handle))


def startup():
    hashes = read_json("checksums.json")
    for name, digest in hashes.items():
        if name.startswith(("models/", "metrics/", "configs/")) or name == "inference.py":
            if hashlib.sha256((BUNDLE / name).read_bytes()).hexdigest() != digest:
                raise RuntimeError(f"Dosya bütünlüğü bozuk: {name}")
    config = read_json("configs/inference.json")
    result = read_json("metrics/test.json")
    assert config == result["choice"]
    for key in KEYS:
        model, _ = engine.load(key)
        if model.count_params() != result["automatic"][key]["params"]:
            raise RuntimeError(f"Model {key} ve rapor uyuşmuyor.")
    return dict(result=result, equal=entries("equal_pass_validation.csv"),
                history=entries("history.csv"), runtime=read_json("metrics/runtime.json"))


@asynccontextmanager
async def lifespan(app):
    app.state.report = await run_in_threadpool(startup)
    app.state.queue = asyncio.Semaphore(1)
    yield
    engine.load.cache_clear()


app = FastAPI(title="ChromaSense V2.1", lifespan=lifespan, docs_url=None, redoc_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])


class Hint(BaseModel):
    model_config = ConfigDict(extra="forbid")
    x: float = Field(ge=0, lt=1)
    y: float = Field(ge=0, lt=1)
    color: str = Field(pattern=r"^#[0-9a-fA-F]{6}$")


class Options(BaseModel):
    model_config = ConfigDict(extra="forbid")
    key: Literal["A", "B", "C"] = "C"
    # Legacy V2 requests omit coherence. The studio always sends a number.
    coherence: float | None = Field(default=None, ge=0, le=1)
    threshold: float | None = Field(default=None, ge=1, le=35)
    saturation: float = Field(default=1., ge=0, le=2)
    hints: list[Hint] = Field(default_factory=list, max_length=10)
    mode: Literal["source", "preview", "error", "export"] = "preview"


def open_rgb(raw):
    with Image.open(io.BytesIO(raw), formats=["JPEG", "PNG", "WEBP", "HEIF"]) as im:
        if im.width * im.height > PIXELS or max(im.size) > 16000:
            raise HTTPException(413, "Görüntü en fazla 50 MP ve uzun kenarı en fazla 16.000 piksel olmalı.")
        if getattr(im, "is_animated", False):
            raise HTTPException(422, "Lütfen hareketli olmayan bir fotoğraf seçin.")
        if "A" in im.getbands() or "transparency" in im.info:
            rgba = im.convert("RGBA")
            bg = Image.new("RGB", im.size, "white")
            bg.paste(rgba, mask=rgba.getchannel("A"))
            bg.info = im.info.copy()
            im = bg
        return engine.image_rgb(im)


def has_color(rgb):
    thumb = rgb.reduce(max(1, max(rgb.size)//300))
    thumb.thumbnail((240, 240))
    a = np.asarray(thumb)
    return bool(np.mean(np.ptp(a, axis=-1) > 8) > .005)


def heatmap(reference, prediction):
    # Use a common display scale and evaluate only the visible image.
    ref = reference.copy()
    ref.thumbnail((MAP_SIZE, MAP_SIZE), Image.Resampling.LANCZOS)
    pred = prediction.resize(ref.size, Image.Resampling.LANCZOS)
    def lab(im):
        return engine.to_lab(np.asarray(im, dtype=np.float32) / 255.).numpy()
    delta = deltaE_ciede2000(lab(ref), lab(pred))
    if not np.isfinite(delta).all():
        raise FloatingPointError("Renk hatası hesaplanamadı.")
    stops = np.array([[16,13,50],[77,25,113],[164,43,93],[238,97,48],[255,182,56],[255,254,182]])
    t = np.clip(delta/35, 0, 1)
    values = np.stack([np.interp(t, np.linspace(0,1,len(stops)), channel) for channel in stops.T], axis=-1)
    return Image.fromarray(np.rint(values).astype(np.uint8)), float(delta.mean())


def process(raw, opt):
    start = time.perf_counter()
    try:
        rgb = open_rgb(raw)
    except Image.DecompressionBombError:
        raise HTTPException(413, "Görüntü boyutu sınırı aşıyor.")
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError, OverflowError):
        raise HTTPException(422, "Fotoğraf okunamadı. JPG, PNG, WebP veya HEIC deneyin.")
    width, height = rgb.size
    meta = {"X-Width":str(width), "X-Height":str(height)}
    # Only grayscale and explicit hints enter the model. The optional region
    # guard uses the reference separately, after prediction.
    gray = luminance(rgb)
    if opt.mode != "export":
        gray = small(gray)
    if opt.mode == "source":
        meta["X-Reference"] = "1" if has_color(rgb) else "0"
        result = gray
    else:
        reference = None
        if opt.threshold is not None and opt.hints and has_color(rgb):
            reference = rgb
        if opt.mode != "error":
            del rgb
        result = colorize(gray, opt, reference)
        if opt.mode == "error":
            if not has_color(rgb):
                raise HTTPException(422, "Renk hatası için renkli bir kaynak gerekli.")
            result, score = heatmap(rgb, result)
            meta["X-Delta"] = f"{score:.3f}"
        if opt.mode == "export":
            meta["Content-Disposition"] = f'attachment; filename="ChromaSense-{opt.key}.png"'
    buffer = io.BytesIO()
    result.save(buffer, "PNG", compress_level=2)
    meta["X-Elapsed"] = str(round((time.perf_counter()-start)*1000))
    return Response(buffer.getvalue(), media_type="image/png", headers={**meta, "Cache-Control":"no-store"})


@app.get("/api/info")
def info():
    return {"app":NAME, "version":"2.1", "winner":app.state.report["result"]["choice"]["winner"],
            "models":KEYS, "limit":LIMIT}


@app.get("/api/report")
def report():
    return app.state.report


@app.post("/api/image")
async def image(request: Request):
    # No CORS. The custom header also prevents cross-site form posts.
    raw_opts = request.headers.get("x-chroma")
    if not raw_opts or len(raw_opts)>4096:
        raise HTTPException(400, "Geçersiz ayarlar.")
    try:
        opt = Options.model_validate_json(raw_opts)
    except ValidationError:
        raise HTTPException(422, "Model, bölge uyumu, doygunluk veya ipucu ayarlarını kontrol edin.")
    msg = "Fotoğraf en fazla 35 MB olabilir."
    if int(request.headers.get('content-length') or 0)>LIMIT:
        raise HTTPException(413, msg)
    async with app.state.queue:
        buf = bytearray()
        try:
            async for chunk in request.stream():
                if len(buf)+len(chunk)>LIMIT:
                    raise HTTPException(413,msg)
                buf.extend(chunk)
        except ClientDisconnect:
            return Response(status_code=499)
        if await request.is_disconnected():
            return Response(status_code=499)
        try:
            return await run_in_threadpool(process, buf, opt)
        except HTTPException:
            raise
        except Exception:
            log.exception("Görsel işleme hatası")
            raise HTTPException(500,"Görüntü işlenemedi. Ayarları sıfırlayıp tekrar deneyin.")


app.mount("/", StaticFiles(directory=ROOT.parent/"frontend"/"dist", html=True,check_dir=False), name="studio")
