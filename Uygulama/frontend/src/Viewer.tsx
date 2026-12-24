import { useEffect, useLayoutEffect, useRef, useState } from "react";
import {
  ChevronsLeftRight,
  Maximize,
  Minimize,
  Image as ImageIcon,
  Minus,
  Plus,
  Columns2,
  Square,
  Flame,
  LoaderCircle,
  X,
} from "lucide-react";
import { type Point, type Source, type Picture, num } from "./api";
export type Mode = "split" | "result" | "heat";
type Props = {
  photo: Source;
  display?: Picture;
  mode: Mode;
  changeMode: (m: Mode) => void;
  hints: Point[];
  picking: boolean;
  add: (p: Point) => void;
  remove: (i: number) => void;
  color: string;
  busy: boolean;
};
const clamp = (x: number, a: number, b: number) => Math.min(b, Math.max(a, x));
export default function Viewer({
  photo,
  display,
  mode,
  changeMode,
  hints,
  picking,
  add,
  remove,
  color,
  busy,
}: Props) {
  const [split, setSplit] = useState(43);
  const [large, setLarge] = useState(false);
  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [box, setBox] = useState({ w: 0, h: 0 });
  const area = useRef<HTMLDivElement>(null);
  const drag = useRef<{
    startX: number;
    startY: number;
    px: number;
    py: number;
    kind: "drag" | "point" | "slider";
  } | null>(null);
  useLayoutEffect(() => {
    const el = area.current!;
    const update = () => setBox({ w: el.clientWidth, h: el.clientHeight });
    update();
    const observer = new ResizeObserver(update);
    observer.observe(el);
    return () => observer.disconnect();
  }, []);
  useEffect(() => {
    if (!large) return;
    const close = (e: KeyboardEvent) => {
      if (e.key === "Escape") setLarge(false);
    };
    document.addEventListener("keydown", close);
    document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", close);
      document.body.style.overflow = "";
    };
  }, [large]);
  const ratio = photo.width / photo.height;
  const fit = Math.min(box.w / photo.width, box.h / photo.height);
  const w = photo.width * fit * zoom,
    h = photo.height * fit * zoom;
  const dx = Math.max(0, (w - box.w) / 2),
    dy = Math.max(0, (h - box.h) / 2);
  const px = clamp(pan.x, -dx, dx),
    py = clamp(pan.y, -dy, dy);
  const x = (box.w - w) / 2 + px,
    y = (box.h - h) / 2 + py;
  const frame = { width: w, height: h, left: x, top: y };
  const left = Math.max(0, x),
    right = Math.min(box.w, x + w);
  const boundary = left + ((right - left) * split) / 100;
  const isSplit = mode === "split";
  const canPick = picking && mode !== "heat";
  const slide = (clientX: number) =>
    setSplit(
      clamp(
        ((clientX - area.current!.getBoundingClientRect().left - left) /
          (right - left)) *
          100,
        0,
        100,
      ),
    );
  function down(e: React.PointerEvent<HTMLDivElement>) {
    if (e.button !== 0 || !e.isPrimary || !w) return;
    const kind = (e.target as HTMLElement).closest("[data-handle]")
      ? "slider"
      : canPick
        ? "point"
        : zoom > 1
          ? "drag"
          : isSplit
            ? "slider"
            : "drag";
    drag.current = { startX: e.clientX, startY: e.clientY, px, py, kind };
    e.currentTarget.setPointerCapture(e.pointerId);
    if (kind === "slider") slide(e.clientX);
  }
  function move(e: React.PointerEvent<HTMLDivElement>) {
    const d = drag.current;
    if (!d || !e.isPrimary) return;
    if (d.kind === "slider") slide(e.clientX);
    if (d.kind === "drag")
      setPan({
        x: d.px + e.clientX - d.startX,
        y: d.py + e.clientY - d.startY,
      });
  }
  function up(e: React.PointerEvent<HTMLDivElement>) {
    const d = drag.current;
    drag.current = null;
    if (
      d?.kind !== "point" ||
      Math.hypot(e.clientX - d.startX, e.clientY - d.startY) > 9
    )
      return;
    const r = e.currentTarget.getBoundingClientRect();
    const xx = (e.clientX - r.left - x) / w,
      yy = (e.clientY - r.top - y) / h;
    if (xx >= 0 && xx < 1 && yy >= 0 && yy < 1) add({ x: xx, y: yy, color });
  }
  const setView = (m: Mode) => {
    if (m === "split" && !isSplit) setSplit(43);
    changeMode(m);
  };
  const scale = (n: number) => {
    setZoom(n);
    if (n === 1) setPan({ x: 0, y: 0 });
  };
  const tools = [
    ["split", "Önce ve sonra", Columns2],
    ["result", "Sadece sonuç", Square],
    ["heat", "Renk hata haritası", Flame],
  ] as const;
  return (
    <section
      className={"viewer panel" + (large ? " expanded" : "")}
      aria-label="Fotoğraf önizlemesi"
    >
      <div
        className={
          "viewport " +
          (canPick ? "point" : zoom > 1 ? "pan" : isSplit ? "slide" : "")
        }
        style={{ "--ratio": ratio } as React.CSSProperties}
        ref={area}
        onPointerDown={down}
        onPointerMove={move}
        onPointerUp={up}
        onPointerCancel={() => (drag.current = null)}
      >
        {w > 0 && (
          <>
            <img
              className="layer"
              src={photo.url}
              style={frame}
              draggable={false}
              alt="Gri girdi"
            />
            {display && (
              <img
                className="layer"
                draggable={false}
                src={display.url}
                alt={
                  mode === "heat"
                    ? "Renk hatası"
                    : "Modelin renklendirdiği fotoğraf"
                }
                style={{
                  ...frame,
                  clipPath: isSplit
                    ? "inset(0 0 0 " + Math.max(0, boundary - x) + "px)"
                    : undefined,
                }}
              />
            )}
            {isSplit && (
              <>
                <span className="image-tag before" style={{ left: left + 15 }}>
                  Önce
                </span>
                <span
                  className="image-tag after"
                  style={{ right: box.w - right + 15 }}
                >
                  Sonra
                </span>
                <div
                  className="divider"
                  data-handle
                  style={{ left: boundary }}
                  role="slider"
                  tabIndex={0}
                  aria-label="Önce ve sonra ayırıcı"
                  aria-valuemin={0}
                  aria-valuemax={100}
                  aria-valuenow={Math.round(split)}
                  onKeyDown={(e) => {
                    if (
                      ["ArrowLeft", "ArrowRight", "Home", "End"].includes(e.key)
                    ) {
                      e.preventDefault();
                      setSplit(
                        e.key === "Home"
                          ? 0
                          : e.key === "End"
                            ? 100
                            : clamp(
                                split + (e.key === "ArrowRight" ? 4 : -4),
                                0,
                                100,
                              ),
                      );
                    }
                  }}
                >
                  <span>
                    <ChevronsLeftRight size={23} strokeWidth={2.3} />
                  </span>
                </div>
              </>
            )}
            {canPick &&
              hints.map((p, i) => (
                <button
                  key={i}
                  className="marker"
                  style={{
                    left: x + p.x * w,
                    top: y + p.y * h,
                    backgroundColor: p.color,
                  }}
                  aria-label={String(i + 1) + ". ipucunu kaldır"}
                  title="İpucunu kaldır"
                  onPointerDown={(e) => e.stopPropagation()}
                  onClick={() => remove(i)}
                >
                  <X size={12} />
                </button>
              ))}
            {busy && (
              <span className="thinking">
                <LoaderCircle className="spin" size={15} />
                İşleniyor
              </span>
            )}
            {mode === "heat" && display && (
              <div className="scale">
                ΔE00&ensp;{num(display.delta)} <span>0</span>
                <i />
                35+
              </div>
            )}
          </>
        )}
      </div>
      <div className="toolbar">
        <div className="file">
          <ImageIcon size={16} />
          <b title={photo.file.name}>{photo.file.name}</b>
          <span>
            {photo.width} × {photo.height}
          </span>
        </div>
        <div className="modes">
          {tools.map(([id, label, Icon]) => (
            <button
              key={id}
              aria-pressed={mode === id}
              title={
                id === "heat" && !photo.hasColor
                  ? "Renkli referans gerekli"
                  : label
              }
              aria-label={label}
              disabled={id === "heat" && !photo.hasColor}
              onClick={() => setView(id)}
            >
              <Icon size={17} />
            </button>
          ))}
        </div>
        <div className="zoom">
          <button
            className="icon"
            title="Uzaklaştır"
            aria-label="Uzaklaştır"
            disabled={zoom <= 1}
            onClick={() => scale(zoom - 0.25)}
          >
            <Minus size={16} />
          </button>
          <button
            className="percent"
            aria-label="Yakınlaştırmayı sıfırla"
            title="Görüntüyü sığdır"
            onClick={() => scale(1)}
          >
            {Math.round(zoom * 100)}%
          </button>
          <button
            className="icon"
            title="Yakınlaştır"
            aria-label="Yakınlaştır"
            disabled={zoom >= 3}
            onClick={() => scale(zoom + 0.25)}
          >
            <Plus size={16} />
          </button>
          <i />
          <button
            className="icon"
            title={large ? "Küçült" : "Tam ekran"}
            aria-label={large ? "Küçült" : "Tam ekran"}
            onClick={() => setLarge(!large)}
          >
            {large ? <Minimize size={17} /> : <Maximize size={17} />}
          </button>
        </div>
      </div>
    </section>
  );
}
