import React, { useState, useEffect, useRef } from "react";
import { createRoot } from "react-dom/client";
import {
  SlidersHorizontal,
  Columns3,
  ChartNoAxesCombined,
  CircleHelp,
  Upload,
  Download,
  Check,
  LoaderCircle,
  X,
  Undo2,
  Trash2,
  Plus,
  Info,
  RotateCcw,
  Layers3,
  ImagePlus,
  ArrowUpRight,
  Network,
  Box,
  LockKeyhole,
} from "lucide-react";
import "@fontsource-variable/inter";
import {
  models,
  keys,
  samples,
  sampleURL,
  defaults,
  readSource,
  render,
  processImage,
  save,
  message,
  type Key,
  type Source,
  type Settings,
  type Point,
  type Picture,
} from "./api";
import Viewer, { type Mode } from "./Viewer";
import Performance from "./Performance";
import "./style.css";

const tabs = [
  ["studio", "Stüdyo", SlidersHorizontal],
  ["compare", "Karşılaştır", Columns3],
  ["performance", "Performans", ChartNoAxesCombined],
] as const;
type Tab = (typeof tabs)[number][0];
const colors = [
  "#F0505F",
  "#FF942C",
  "#F6C746",
  "#37B878",
  "#21B7CA",
  "#4884F4",
  "#9255EA",
];
const aspectName = {
  C: "EfficientNetB3 + Attention",
  A: "CNN Autoencoder",
  B: "U-Net",
};
const icons = { C: Layers3, B: Network, A: Box };
function App() {
  const [tab, setTab] = useState<Tab>("studio");
  const [photo, setPhoto] = useState<Source>();
  const [settings, setSettings] = useState<Settings>({
    ...defaults,
    saturation: 1.6,
  });
  const [mode, setMode] = useState<Mode>("split");
  const [picking, setPicking] = useState(false);
  const [color, setColor] = useState(colors[0]);
  const [help, setHelp] = useState(false);
  const [online, setOnline] = useState<boolean>();
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [drop, setDrop] = useState(false);
  const [retry, setRetry] = useState(0);
  const [outputs, setOutputs] = useState<
    Partial<Record<Key, Picture & { id: string }>>
  >({});
  const [heat, setHeat] = useState<Picture>();
  const upload = useRef<HTMLInputElement>(null);
  const picker = useRef<HTMLInputElement>(null);
  const controller = useRef<AbortController | null>(null);
  const fileId = useRef(0);
  const [sourceId, setSourceId] = useState(0);
  const cache = useRef(new Map<string, Picture>());
  const { hints, key, saturation, coherence, threshold } = settings;
  const lastThreshold = useRef(defaults.threshold);
  const lastCoherence = useRef(defaults.coherence);
  function setCoherence(value: number) {
    if (value > 0) lastCoherence.current = value;
    adjust({ coherence: value });
  }
  const request = (k: Key, heat = false) =>
    JSON.stringify([
      sourceId,
      k,
      saturation,
      coherence,
      hints.length ? threshold : null,
      hints,
      heat,
    ]);
  const ready = (k: Key) => outputs[k]?.id === request(k);
  const adjust = (patch: Partial<Settings>) =>
    setSettings((s) => ({ ...s, ...patch }));
  const reset = () => {
    lastCoherence.current = defaults.coherence;
    lastThreshold.current = defaults.threshold;
    setSettings(defaults);
    setColor(colors[0]);
    setPicking(false);
    setMode("split");
  };
  async function load(fileOrSample: File | string) {
    controller.current?.abort();
    const ac = (controller.current = new AbortController());
    setLoading(true);
    setError("");
    try {
      let file: File;
      if (typeof fileOrSample === "string") {
        const res = await fetch(sampleURL(fileOrSample), { signal: ac.signal });
        if (!res.ok) throw Error("Örnek bulunamadı.");
        const name = samples.find((s) => s[0] === fileOrSample)![1];
        file = new File([await res.blob()], name + ".jpg", {
          type: "image/jpeg",
        });
      } else file = fileOrSample;
      const source = await readSource(
        file,
        ac.signal,
        typeof fileOrSample === "string" ? fileOrSample : undefined,
      );
      if (ac.signal.aborted) {
        URL.revokeObjectURL(source.url);
        return;
      }
      fileId.current++;
      setSourceId(fileId.current);
      setPhoto(source);
      setOutputs({});
      setHeat(undefined);
      lastCoherence.current = defaults.coherence;
      lastThreshold.current = defaults.threshold;
      setSettings({
        ...defaults,
        saturation: source.sample === "alps" ? 1.6 : 1,
      });
      setMode("split");
      setPicking(false);
      setBusy(true);
      setOnline(true);
      if (tab === "performance") setTab("studio");
    } catch (e) {
      if (!ac.signal.aborted) setError(message(e));
    } finally {
      if (!ac.signal.aborted) setLoading(false);
    }
  }
  useEffect(() => {
    void load(samples[0][0]);
    const ping = () =>
      fetch("/api/info", { cache: "no-store" })
        .then((r) => r.json())
        .then((d) => setOnline(d.app === "chromasense-v2"))
        .catch(() => setOnline(false));
    void ping();
    const timer = setInterval(ping, 30000);
    return () => {
      clearInterval(timer);
      controller.current?.abort();
    };
  }, []);
  useEffect(
    () => () => {
      if (photo) URL.revokeObjectURL(photo.url);
      cache.current.forEach((v) => URL.revokeObjectURL(v.url));
      cache.current.clear();
    },
    [photo],
  );
  useEffect(() => {
    if (!photo || tab === "performance") return;
    const ac = new AbortController();
    const isHeat = tab === "studio" && mode === "heat";
    const list: Key[] = tab === "compare" ? [...keys] : [key];

    setBusy(true);
    if (isHeat) setHeat(undefined);
    async function run() {
      for (const k of list) {
        const id = request(k, isHeat);
        let out = cache.current.get(id);
        if (!out) {
          out = await render(
            photo!,
            { key: k, saturation, coherence, threshold, hints },
            isHeat,
            ac.signal,
          );
          if (ac.signal.aborted) {
            URL.revokeObjectURL(out.url);
            return;
          }
          cache.current.set(id, out);
        }
        if (isHeat) setHeat(out);
        else setOutputs((prev) => ({ ...prev, [k]: { ...out, id } }));
      }
      const keep = list.map((k) => request(k, isHeat));
      for (const [id, v] of cache.current) {
        if (cache.current.size <= 12) break;
        if (!keep.includes(id)) {
          URL.revokeObjectURL(v.url);
          cache.current.delete(id);
        }
      }
    }
    const timer = setTimeout(() => {
      run()
        .catch((e) => {
          if (!ac.signal.aborted) {
            setError(message(e));
            if (isHeat) setMode("split");
            else setOutputs({});
          }
        })
        .finally(() => {
          if (!ac.signal.aborted) setBusy(false);
        });
    }, 100);
    return () => {
      ac.abort();
      clearTimeout(timer);
    };
  }, [
    photo,
    sourceId,
    tab,
    mode,
    key,
    hints,
    saturation,
    coherence,
    threshold,
    retry,
  ]);
  async function download(k: Key) {
    if (!photo || saving) return;
    setSaving(true);
    setError("");
    try {
      const { blob } = await processImage(photo.file, "export", {
        ...settings,
        key: k,
      });
      save(
        blob,
        photo.file.name.replace(/\.[^.]+$/, "") + "-ChromaSense-" + k + ".png",
      );
    } catch (e) {
      setError(message(e));
    } finally {
      setSaving(false);
    }
  }
  function add(p: Point) {
    if (hints.length >= 10) {
      setError(
        "En fazla 10 ipucu ekleyebilirsiniz. Bir noktayı silip tekrar deneyin.",
      );
      return;
    }
    adjust({ hints: [...hints, p] });
  }
  const remove = (index: number) =>
    adjust({ hints: hints.filter((_, i) => i !== index) });
  const pickColor = (hex: string) => {
    setColor(hex);
    setPicking(true);
    setMode("result");
  };
  const openStudio = (k: Key) => {
    setTab("studio");
    setMode("split");
    adjust({ key: k });
  };
  function chooseTab(t: Tab) {
    setTab(t);
    setError("");
    window.scrollTo({ top: 0 });
  }
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setHelp(false);
        setDrop(false);
        setError("");
      }
      if (
        (e.metaKey || e.ctrlKey) &&
        e.key.toLowerCase() === "z" &&
        tab === "studio" &&
        hints.length &&
        !help
      ) {
        e.preventDefault();
        remove(hints.length - 1);
      }
    };
    const onPaste = (e: ClipboardEvent) => {
      const f = e.clipboardData?.files[0];
      if (f?.type.startsWith("image/")) void load(f);
    };
    window.addEventListener("keydown", onKey);
    window.addEventListener("paste", onPaste);
    return () => {
      window.removeEventListener("keydown", onKey);
      window.removeEventListener("paste", onPaste);
    };
  });
  const disabled = loading || !photo;
  const heading = {
    studio: "Renklendirme stüdyosu",
    compare: "Model karşılaştırması",
    performance: "Model performansı",
  };
  return (
    <div
      className="app"
      onDragOver={(e) => {
        e.preventDefault();
        if (e.dataTransfer.types.includes("Files")) setDrop(true);
      }}
      onDragLeave={(e) => {
        if (!e.relatedTarget) setDrop(false);
      }}
      onDrop={(e) => {
        e.preventDefault();
        setDrop(false);
        if (e.dataTransfer.files[0]) void load(e.dataTransfer.files[0]);
      }}
    >
      <header>
        <div className="wrap top">
          <button className="brand" onClick={() => chooseTab("studio")}>
            <img src="/logo.svg" alt="" />
            ChromaSense<span>V2.1</span>
          </button>
          <nav aria-label="Ana menü">
            {tabs.map(([id, label, I]) => (
              <button
                key={id}
                onClick={() => chooseTab(id)}
                aria-current={id === tab ? "page" : undefined}
              >
                <I size={17} />
                {label}
              </button>
            ))}
          </nav>
          <div className="utilities">
            <span
              className={"status " + (online ? "ok" : "")}
              title="Yalnız bu bilgisayarda çalışır"
            >
              <i />
              {online === undefined
                ? "Bağlanıyor"
                : online
                  ? "Yerel mod"
                  : "Bağlantı yok"}
            </span>
            <button
              aria-label="Yardım"
              className="icon"
              title="Yardım"
              onClick={() => setHelp(true)}
            >
              <CircleHelp size={20} />
            </button>
          </div>
        </div>
      </header>
      <main className="wrap">
        <div className="page-head">
          <h1>{heading[tab]}</h1>
          {tab !== "performance" ? (
            <button
              className="btn upload"
              onClick={() => upload.current?.click()}
              disabled={loading}
            >
              {loading ? (
                <LoaderCircle size={18} className="spin" />
              ) : (
                <Upload size={17} />
              )}
              Fotoğraf yükle
            </button>
          ) : (
            <span className="dataset">MS COCO 2017 · 4.000 test görüntüsü</span>
          )}
          <input
            ref={upload}
            hidden
            type="file"
            accept="image/jpeg,image/png,image/webp,.heic,.heif"
            aria-label="Fotoğraf seç"
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) void load(f);
              e.target.value = "";
            }}
          />
        </div>
        {tab === "performance" ? (
          <Performance />
        ) : !photo ? (
          <div className="empty panel">
            {loading ? (
              <>
                <LoaderCircle size={32} className="spin" />
                Örnek hazırlanıyor…
              </>
            ) : (
              <>
                <ImagePlus size={32} />
                <button className="btn" onClick={() => load(samples[0][0])}>
                  Yeniden dene
                </button>
              </>
            )}
          </div>
        ) : (
          <>
            {tab === "studio" ? (
              <div className="studio">
                <div className="workspace">
                  <Viewer
                    key={sourceId}
                    photo={photo}
                    display={mode === "heat" ? heat : outputs[key]}
                    mode={mode}
                    changeMode={(m) => {
                      setMode(m);
                      if (m === "heat") setPicking(false);
                    }}
                    busy={busy || loading}
                    color={color}
                    hints={hints}
                    picking={picking}
                    add={add}
                    remove={remove}
                  />
                  <div className="examples">
                    <div className="line">
                      <h3>Örnek fotoğraflar</h3>
                      <span className="local">
                        <LockKeyhole size={13} />
                        Fotoğraflarınız cihazınızda kalır
                      </span>
                    </div>
                    <div className="examples-strip">
                      {samples.map(([id, label]) => (
                        <button
                          key={id}
                          title={label}
                          aria-label={label + " örneğini aç"}
                          aria-pressed={id === photo.sample}
                          onClick={() => load(id)}
                        >
                          <img alt={label} src={sampleURL(id)} />
                          {id === photo.sample && (
                            <span>
                              <Check size={12} strokeWidth={3} />
                            </span>
                          )}
                        </button>
                      ))}
                    </div>
                  </div>
                </div>
                <aside className="panel settings">
                  <div className="line settings-top">
                    <h2>
                      <SlidersHorizontal size={19} />
                      Ayarlar
                    </h2>
                    <button className="soft" onClick={reset}>
                      <RotateCcw size={14} />
                      Sıfırla
                    </button>
                  </div>
                  <section>
                    <h3>Renklendirme modeli</h3>
                    <div className="model-list">
                      {keys.map((k) => {
                        const Icon = icons[k];
                        return (
                          <button
                            key={k}
                            className="model"
                            aria-pressed={key === k}
                            onClick={() => adjust({ key: k })}
                          >
                            <span className="model-icon">
                              <Icon size={19} />
                            </span>
                            <span className="model-name">
                              {models[k].name}
                              {k === "C" && <small>Attention</small>}
                            </span>
                            {k === "C" && <span className="rec">Önerilen</span>}
                            <span className="radio" />
                          </button>
                        );
                      })}
                    </div>
                  </section>
                  <section className="saturation">
                    <div className="line">
                      <h3>
                        <label htmlFor="sat">Doygunluk</label>
                      </h3>
                      <button
                        title="Doygunluğu %100 yap"
                        className="value"
                        onClick={() => adjust({ saturation: 1 })}
                      >
                        %{Math.round(saturation * 100)}
                      </button>
                    </div>
                    <input
                      id="sat"
                      className="range"
                      type="range"
                      min="0"
                      max="200"
                      step="1"
                      value={Math.round(saturation * 100)}
                      style={
                        {
                          "--fill": saturation * 50 + "%",
                        } as React.CSSProperties
                      }
                      onChange={(e) =>
                        adjust({ saturation: +e.target.value / 100 })
                      }
                    />
                    <div className="line region-title">
                      <h3>
                        <label htmlFor="coherence">Bölge uyumu</label>
                        <button
                          className="info"
                          title="Bölge uyumu hakkında"
                          onClick={() => setHelp(true)}
                        >
                          <Info size={15} />
                        </button>
                      </h3>
                      <button
                        className="value"
                        title={
                          coherence
                            ? "Bölge uyumunu kapat"
                            : "Son ayarı geri getir"
                        }
                        onClick={() =>
                          setCoherence(coherence ? 0 : lastCoherence.current)
                        }
                      >
                        {coherence
                          ? "%" + Math.round(coherence * 100)
                          : "Kapalı"}
                      </button>
                    </div>
                    <input
                      type="range"
                      id="coherence"
                      className="range"
                      min="0"
                      max="100"
                      step="1"
                      value={Math.round(coherence * 100)}
                      aria-valuetext={
                        coherence ? "%" + Math.round(coherence * 100) : "Kapalı"
                      }
                      style={
                        {
                          "--fill": coherence * 100 + "%",
                        } as React.CSSProperties
                      }
                      onChange={(e) => setCoherence(+e.target.value / 100)}
                    />
                    <div className="line region-title">
                      <h3>
                        <label htmlFor="threshold">Fark eşiği</label>
                        <button
                          className="info"
                          title="Fark eşiği hakkında"
                          onClick={() => setHelp(true)}
                        >
                          <Info size={15} />
                        </button>
                      </h3>
                      <button
                        className="value"
                        title={
                          threshold === null
                            ? "Sınır korumasını aç"
                            : "Sınır korumasını kapat"
                        }
                        onClick={() => {
                          if (threshold !== null)
                            lastThreshold.current = threshold;
                          adjust({
                            threshold:
                              threshold === null ? lastThreshold.current : null,
                          });
                        }}
                      >
                        {threshold === null
                          ? "Kapalı"
                          : photo?.hasColor
                            ? "ΔE00 " + threshold
                            : threshold}
                      </button>
                    </div>
                    <input
                      type="range"
                      id="threshold"
                      className="range"
                      min="1"
                      max="35"
                      step="1"
                      value={threshold ?? 1}
                      aria-valuetext={
                        threshold === null ? "Kapalı" : String(threshold)
                      }
                      style={
                        {
                          "--fill": (((threshold ?? 1) - 1) * 100) / 34 + "%",
                        } as React.CSSProperties
                      }
                      onChange={(e) => adjust({ threshold: +e.target.value })}
                    />
                    <p className="region-note">
                      {threshold === null
                        ? "Sınır koruması kapalı. İpuçları yerel kalır."
                        : photo.hasColor
                          ? "Sınırlar renkli asıldan belirlenir. Taşma varsa eşiği düşürün."
                          : "Sınırlar parlaklık ve dokuya bağlıdır. Taşma varsa eşiği düşürün."}
                    </p>
                  </section>
                  <section className="hints">
                    <div className="line">
                      <h3>
                        Renk ipuçları{" "}
                        <button
                          title="Renk ipuçları hakkında"
                          className="info"
                          onClick={() => setHelp(true)}
                        >
                          <Info size={15} />
                        </button>
                      </h3>
                      <button
                        className="toggle"
                        role="switch"
                        aria-label="Nokta ekleme"
                        aria-checked={picking}
                        onClick={() => {
                          setPicking(!picking);
                          if (!picking) setMode("result");
                        }}
                      >
                        <span />
                      </button>
                    </div>
                    <p>
                      {picking
                        ? "Rengi uygulamak için fotoğrafa tıklayın."
                        : hints.length
                          ? "Noktalar uygulanıyor. Düzenlemek için açın."
                          : "Bir renk seçip fotoğrafa nokta ekleyin."}
                    </p>
                    <div className="palette">
                      {colors.map((c, i) => (
                        <button
                          key={c}
                          className="swatch"
                          style={{ backgroundColor: c }}
                          aria-label={
                            [
                              "Kırmızı",
                              "Turuncu",
                              "Sarı",
                              "Yeşil",
                              "Turkuaz",
                              "Mavi",
                              "Mor",
                            ][i]
                          }
                          aria-pressed={color === c && picking}
                          onClick={() => pickColor(c)}
                        >
                          {color === c && picking && <Check size={16} />}
                        </button>
                      ))}
                      <button
                        className="rainbow swatch"
                        aria-label="Özel renk"
                        title="Özel renk seç"
                        onClick={() => picker.current?.click()}
                        style={
                          !colors.includes(color)
                            ? { background: color }
                            : undefined
                        }
                      >
                        <Plus size={15} />
                      </button>
                      <input
                        ref={picker}
                        type="color"
                        value={color}
                        aria-label="Renk seçici"
                        className="color-picker"
                        onChange={(e) => pickColor(e.target.value)}
                      />
                    </div>
                    <div className="line undo">
                      <span>{hints.length} / 10 nokta</span>
                      <div>
                        <button
                          className="soft"
                          disabled={!hints.length}
                          onClick={() => remove(hints.length - 1)}
                          title="Geri al (⌘Z / Ctrl+Z)"
                        >
                          <Undo2 size={15} />
                          Geri al
                        </button>
                        <button
                          disabled={!hints.length}
                          className="icon"
                          aria-label="Noktaları temizle"
                          title="Noktaları temizle"
                          onClick={() => adjust({ hints: [] })}
                        >
                          <Trash2 size={16} />
                        </button>
                      </div>
                    </div>
                  </section>
                  <div className="download-block">
                    <button
                      className="btn primary"
                      disabled={
                        saving ||
                        busy ||
                        disabled ||
                        (mode !== "heat" && !ready(key))
                      }
                      onClick={() => download(key)}
                    >
                      {saving ? (
                        <LoaderCircle size={18} className="spin" />
                      ) : (
                        <Download size={18} />
                      )}
                      {saving ? "PNG hazırlanıyor…" : "PNG olarak indir"}
                    </button>
                    <span>
                      Orijinal boyut · {photo.width} × {photo.height} px
                    </span>
                  </div>
                </aside>
              </div>
            ) : (
              <section className="compare">
                <div className="compare-head">
                  <b>{photo.file.name}</b>
                  <span>
                    {photo.width} × {photo.height}
                  </span>
                  <span>%{Math.round(saturation * 100)} doygunluk</span>
                  <span>%{Math.round(coherence * 100)} bölge uyumu</span>
                  <span>{hints.length} ipucu</span>
                  {hints.length > 0 && threshold !== null && (
                    <span>
                      Fark eşiği {photo.hasColor ? "ΔE00 " : ""}
                      {threshold}
                    </span>
                  )}
                  <button className="soft" onClick={() => chooseTab("studio")}>
                    <SlidersHorizontal size={15} />
                    Ayarları düzenle
                  </button>
                </div>
                <div className="triptych">
                  {[...keys].reverse().map((k) => (
                    <article className="panel" key={k}>
                      <div className="line">
                        <span
                          className="letter"
                          style={{ background: models[k].color }}
                        >
                          {k}
                        </span>
                        <h3>{aspectName[k]}</h3>
                      </div>
                      <div
                        className="compare-photo"
                        style={{
                          aspectRatio: Math.max(
                            0.72,
                            Math.min(1.8, photo.width / photo.height),
                          ),
                        }}
                      >
                        {ready(k) ? (
                          <img src={outputs[k]!.url} alt={models[k].name} />
                        ) : (
                          <LoaderCircle className="spin" />
                        )}
                      </div>
                      <div className="result-meta">
                        {ready(k) ? (
                          <>Önizleme · {outputs[k]!.ms} ms</>
                        ) : (
                          "İşleniyor…"
                        )}
                      </div>
                      <div className="compare-actions">
                        <button className="soft" onClick={() => openStudio(k)}>
                          Stüdyoda aç
                          <ArrowUpRight size={16} />
                        </button>
                        <button
                          className="btn"
                          onClick={() => download(k)}
                          disabled={busy || saving || !ready(k)}
                        >
                          <Download size={15} />
                          PNG
                        </button>
                      </div>
                    </article>
                  ))}
                </div>
                <p className="compare-note">
                  {busy
                    ? "Aynı fotoğraf üç modelle işleniyor…"
                    : saving
                      ? "Tam çözünürlüklü PNG hazırlanıyor…"
                      : "Tüm modeller aynı gri girdiyi, renk noktalarını ve doygunluğu kullanır."}
                </p>
              </section>
            )}
          </>
        )}
      </main>
      {drop && (
        <div className="drop">
          <ImagePlus size={48} />
          Fotoğrafı buraya bırakın
        </div>
      )}
      {error && (
        <div role="alert" className="toast">
          {error}
          <button
            className="icon"
            aria-label="Mesajı kapat"
            onClick={() => {
              setError("");
              if (!photo) return;
              setRetry((r) => r + 1);
            }}
          >
            <X size={18} />
          </button>
        </div>
      )}
      {help && <Help close={() => setHelp(false)} />}
    </div>
  );
}
function Help({ close }: { close: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    ref.current?.showModal();
  }, []);
  return (
    <dialog
      ref={ref}
      onCancel={close}
      onClick={(e) => {
        if (e.target === e.currentTarget) close();
      }}
    >
      <div className="help">
        <div className="line">
          <h2>Stüdyo rehberi</h2>
          <button className="icon" aria-label="Kapat" onClick={close}>
            <X size={20} />
          </button>
        </div>
        <h3>Fotoğraf ekleme</h3>
        <p>
          JPG, PNG, WebP veya HEIC dosyasını sürükleyin, yapıştırın veya seçin.
          Sınır 35 MB ve 50 MP. Fotoğraflar bu cihazda işlenir.
        </p>
        <h3>Önce ve sonra</h3>
        <p>
          Ayırıcıyı sürükleyin. Araç çubuğundan yalnız sonucu veya renkli
          kaynaklarda hata haritasını açın. Yakınlaştırınca görüntüyü
          sürükleyebilirsiniz. Alpler örneği %160 doygunlukla açılır. Yüklenen
          fotoğraflarda başlangıç değeri %100’dür.
        </p>
        <h3>Bölge uyumu</h3>
        <p>
          Benzer parlaklık ve dokudaki komşu alanların renklerini yakınlaştırır.
          Modelin aynı tonu bulduğu yerleri canlandırır. Örneğin gökyüzünün
          ortasına bir mavi nokta ekleyin. Renk bulutlara taşarsa uyumu azaltın.
          Yüzdeye tıklayarak etkiyi kapatıp tekrar açabilirsiniz. Değer etkinin
          şiddetini gösterir. Renklerin doğruluğunu ölçmez.
        </p>
        <h3>Fark eşiği</h3>
        <p>
          Renk ipucu ekleyince 20 ile başlayın. Renk dışarı taşıyorsa eşiği
          düşürün. Yüzey eksik kalıyorsa artırın. Renkli fotoğraflarda seçilen
          rengin asılla farkı (ΔE00), siyah beyazda parlaklık ve doku farkı
          kullanılır. Renk yalnızca noktaya bağlı bölgeye yayılır. Değere
          tıklayarak sınır korumasını kapatıp açabilirsiniz.
        </p>
        <h3>Renk ipuçları</h3>
        <p>
          Bir renk seçin, ardından nesneye tıklayın. Renk tıkladığınız noktanın
          çevresine yayılır. Sınır koruması açıkken parlak tüylerde ve koyu
          gölgelerde renk etkisi azalır. En fazla 10 nokta ekleyebilirsiniz.
          Noktayı silmek için tekrar tıklayın. ⌘Z veya Ctrl+Z ile geri alın.
          Anahtar, noktaları gizleyerek düzenlemeyi durdurur. Renk etkisini
          kaldırmak için çöp kutusunu kullanın.
        </p>
        <h3>Renk hatası ve kayıt</h3>
        <p>
          Model gri tonlardan olası renkleri tahmin eder. Sarı alanlar renkli
          asıldan daha fazla ayrılır. ΔE00 önizlemede ölçülür. İndirme her zaman
          seçili modelin renklendirilmiş sonucunu orijinal boyutta verir. PNG
          dosyası saydamlık ve EXIF içermez.
        </p>
      </div>
    </dialog>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
