import { useState, useEffect } from "react";
import {
  ChartNoAxesCombined,
  LoaderCircle,
  TrendingDown,
  Layers3,
  Clock3,
} from "lucide-react";
import { models, keys, num, type Key } from "./api";
type Result = {
  n: number;
  epochs: number;
  mae_ab: number;
  de00: number;
  ssim: number;
  psnr: number;
  params: number;
  train_val_min: number;
};
type Report = {
  result: {
    automatic: Record<string, Result>;
    counts: number[];
    test_n: number;
    panel_n: number;
    choice: { winner: Key };
    hints: {
      model: Key;
      hints: number;
      de00: number;
      gain: number;
      fraction_better: number;
    }[];
    paired: {
      reference: string;
      candidate: Key;
      gain: number;
      low95: number;
      high95: number;
      fraction_better: number;
    }[];
  };
  equal: { model: Key; de00: string }[];
  runtime: { elapsed_before_pack_s: number };
};
export default function Performance() {
  const [data, setData] = useState<Report>();
  const [error, setError] = useState(false);
  const [key, setKey] = useState<Key>("C");
  useEffect(() => {
    fetch("/api/report")
      .then((r) => r.json())
      .then(setData)
      .catch(() => setError(true));
  }, []);
  if (error) return <p>Rapor okunamadı. Yerel sunucuyu kontrol edin.</p>;
  if (!data)
    return (
      <div className="empty">
        <LoaderCircle className="spin" />
      </div>
    );
  const { automatic: a, choice, test_n, panel_n, paired, hints } = data.result;
  const top = a[choice.winner];
  const pair = paired.find(
    (p) => p.reference === "Gri" && p.candidate === choice.winner,
  )!;
  const points = hints.filter((h) => h.model === key);
  return (
    <div className="report">
      <div className="stats">
        <article className="panel">
          <Layers3 />
          <div>
            <small>Seçilen model</small>
            <b>{models[choice.winner].name}</b>
          </div>
        </article>
        <article className="panel">
          <ChartNoAxesCombined />
          <div>
            <small>Ortalama ΔE00</small>
            <b>{num(top.de00)}</b>
          </div>
        </article>
        <article className="panel">
          <TrendingDown />
          <div>
            <small>Griye göre hata azalması</small>
            <b>%{num((100 * pair.gain) / a.Gri.de00, 1)}</b>
          </div>
        </article>
        <article className="panel">
          <Clock3 />
          <div>
            <small>T4 · Toplam süre</small>
            <b>{num(data.runtime.elapsed_before_pack_s / 3600, 2)} saat</b>
          </div>
        </article>
      </div>
      <section className="panel">
        <h2>Otomatik renklendirme</h2>
        <p>
          V2 · Bölge uyumu ve renk ipuçları kapalı · {num(test_n, 0)} fotoğraf ·
          ΔE00 renk farkı küçüldükçe tahmin aslına yaklaşır.
        </p>
        <div className="table">
          <table>
            <thead>
              <tr>
                {[
                  "Model",
                  "Tur",
                  "ΔE00 ↓",
                  "MAE-ab ↓",
                  "PSNR ↑",
                  "SSIM ↑",
                  "Parametre",
                ].map((s) => (
                  <th key={s}>{s}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {([...keys, "Gri"] as const).map((k) => (
                <tr key={k} className={k === choice.winner ? "winner" : ""}>
                  <td>
                    {k === "Gri" ? "Gri girdi" : k + " · " + models[k].name}
                  </td>
                  <td>{a[k].epochs || "—"}</td>
                  <td>{num(a[k].de00)}</td>
                  <td>{num(a[k].mae_ab)}</td>
                  <td>{num(a[k].psnr)}</td>
                  <td>{num(a[k].ssim, 4)}</td>
                  <td>{a[k].params ? num(a[k].params, 0) : "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p>
          {choice.winner} modeli testte gri görüntünün renk hatasını
          fotoğrafların %{num(pair.fraction_better * 100, 1)}’inde azalttı.
          Ortalama fark {num(pair.gain)} ΔE00, %95 güven aralığı{" "}
          {num(pair.low95)}–{num(pair.high95)}.
        </p>
      </section>
      <div className="report-duo">
        <section className="panel">
          <div className="line">
            <h2>İpucu etkisi</h2>
            <div className="modes">
              {[...keys].reverse().map((k) => (
                <button
                  key={k}
                  aria-pressed={k === key}
                  onClick={() => setKey(k)}
                >
                  {k}
                </button>
              ))}
            </div>
          </div>
          <p>
            {models[key].name} · {panel_n} fotoğrafta ortalama ΔE00
          </p>
          {points.map((p) => (
            <div key={p.hints} className="metric">
              <span>{p.hints} ipucu</span>
              <span>
                <i
                  style={{
                    width: (p.de00 / 12) * 100 + "%",
                    background: models[key].color,
                  }}
                />
              </span>
              <b>{num(p.de00)}</b>
            </div>
          ))}
          <p>
            İpuçları gerçek renkten örneklendi. On noktanın çevresi her düzeyde
            ölçüm dışında tutuldu. Kullanıcı seçimleri farklı sonuç verebilir.
          </p>
        </section>
        <section className="panel">
          <h2>İlk turda doğrulama</h2>
          <p>Her ağ için 118.287 eğitim ve 1.000 doğrulama fotoğrafı.</p>
          {data.equal.map((r) => (
            <div key={r.model} className="metric">
              <span>Model {r.model}</span>
              <span>
                <i
                  style={{
                    width: (+r.de00 / 12) * 100 + "%",
                    background: models[r.model].color,
                  }}
                />
              </span>
              <b>{num(+r.de00)}</b>
            </div>
          ))}
          <p>
            Model C, ImageNet ağırlıklarıyla başladı ve ikinci turda ince ayar
            gördü. Son testte tüm modeller 256 px girdide yatay çevirme ile çift
            tahmin kullandı.
          </p>
          <p>
            Bu panel eğitim paketindeki ölçümleri gösterir. Stüdyo ayarları
            rapor değerlerini değiştirmez.
          </p>
        </section>
      </div>
    </div>
  );
}
