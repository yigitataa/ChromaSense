export const models = {
  C: { name: "EfficientNetB3", desc: "Attention", color: "#7056ed" },
  B: { name: "U-Net", desc: "Atlama bağlantıları", color: "#169b92" },
  A: { name: "CNN Autoencoder", desc: "Temel model", color: "#da8a36" },
};
export const keys = ["C", "B", "A"] as const;
export type Key = (typeof keys)[number];
export type Point = { x: number; y: number; color: string };
export type Settings = {
  key: Key;
  saturation: number;
  coherence: number;
  threshold: number | null;
  hints: Point[];
};
export type Source = {
  file: File;
  gray: Blob;
  url: string;
  width: number;
  height: number;
  hasColor: boolean;
  sample?: string;
};
export type Picture = { url: string; ms: number; delta: number };
export const samples = [
  ["alps", "Alpler"],
  ["portrait", "Portre"],
  ["town", "Manarola"],
  ["fox", "Tilki"],
  ["boat", "Göl"],
  ["city", "Şehir"],
  ["cabin", "Kamp"],
];
export const sampleURL = (id: string) => "/examples/" + id + ".jpg";
export const defaults: Settings = {
  key: "C",
  saturation: 1,
  coherence: 0.6,
  threshold: 20,
  hints: [],
};
export async function processImage(
  file: Blob,
  mode: "source" | "preview" | "export" | "error",
  options: Settings,
  signal?: AbortSignal,
) {
  const r = await fetch("/api/image", {
    method: "POST",
    body: file,
    headers: {
      "X-Chroma": JSON.stringify({ mode, ...options }),
      "Content-Type": "application/octet-stream",
    },
    signal,
  });
  if (!r.ok)
    throw Error(
      (await r.json().catch(() => ({}))).detail || "Görüntü işlenemedi.",
    );
  const blob = await r.blob();
  if (blob.type !== "image/png") throw Error("Sunucu görüntü döndürmedi.");
  return { blob, headers: r.headers };
}
export async function readSource(
  file: File,
  signal: AbortSignal,
  sample?: string,
): Promise<Source> {
  if (file.size > 35 * 1024 * 1024)
    throw Error("35 MB veya daha küçük bir fotoğraf seçin.");
  const { blob, headers: h } = await processImage(
    file,
    "source",
    defaults,
    signal,
  );
  return {
    file,
    gray: blob,
    url: URL.createObjectURL(blob),
    width: Number(h.get("X-Width")),
    height: Number(h.get("X-Height")),
    hasColor: h.get("X-Reference") === "1",
    sample,
  };
}
export async function render(
  s: Source,
  opt: Settings,
  heat: boolean,
  signal: AbortSignal,
): Promise<Picture> {
  const { blob, headers: h } = await processImage(
    heat || (s.hasColor && opt.threshold !== null && opt.hints.length > 0)
      ? s.file
      : s.gray,
    heat ? "error" : "preview",
    opt,
    signal,
  );
  return {
    url: URL.createObjectURL(blob),
    ms: Number(h.get("X-Elapsed")),
    delta: Number(h.get("X-Delta")),
  };
}
export function save(blob: Blob, filename: string) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = filename;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(link.href), 30000);
}
export const num = (x: number, n = 2) =>
  x.toLocaleString("tr-TR", {
    minimumFractionDigits: n,
    maximumFractionDigits: n,
  });
export const message = (e: unknown) =>
  e instanceof Error && !(e instanceof TypeError)
    ? e.message
    : "Yerel sunucuya erişilemiyor. ChromaSense’i yeniden başlatın.";
