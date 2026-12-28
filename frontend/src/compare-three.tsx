import { useEffect, useId, useState } from "react";
import type { BikeDetail, Locale } from "./api";
import { Button } from "./components/ui/button";
import { cutoutFile } from "./cutouts";
import { modelPath } from "./live-model";

export const comparePair = [
  {
    slug: "giant-escape-disc-2",
    note: { vi: "Lốp Giant S-X2 700 × 38c, có lớp chống đâm thủng theo thông số.", en: "Giant S-X2 700 × 38c tires, listed with puncture protection." },
    source: "Giant Việt Nam",
    url: "https://giant.vn/shop/xe-dap-duong-pho-touring-giant-escape-2-disc-phanh-dia-banh-700c-2025/",
  },
  {
    slug: "trek-fx-2-gen-4",
    note: { vi: "Lốp Bontrager H2 Comp 700 × 35 mm, mép lốp tanh thép.", en: "Bontrager H2 Comp 700 × 35 mm tires with a wire bead." },
    source: "Ride Plus",
    url: "https://rideplus.vn/products/xe-dap-the-thao-thanh-pho-trek-fx2-gen4",
  },
];

export const comparePairSearch = `?${new URLSearchParams(comparePair.map(({ slug }) => ["bike", slug]))}`;

const angles = [
  { orbit: "0deg 90deg auto", vi: "Ngang", en: "Side" },
  { orbit: "45deg 75deg auto", vi: "Góc chéo", en: "Three-quarter" },
  { orbit: "90deg 90deg auto", vi: "Chính diện", en: "Front" },
];

export function CompareThree({ bikes, locale }: { bikes: BikeDetail[]; locale: Locale }) {
  const vi = locale === "vi";
  const heading = useId();
  const [active, setActive] = useState(false);
  const [failed, setFailed] = useState(false);
  const [angle, setAngle] = useState(angles[0]);
  const [drawn, setDrawn] = useState<string[]>([]);
  const [Scene, setScene] = useState<typeof import("./model-scene").ModelScene>();
  const ready = active && !failed && drawn.length === bikes.length;

  useEffect(() => {
    if (!active || Scene) return;
    let current = true;
    void import("./model-scene").then(({ ModelScene }) => {
      if (current) setScene(() => ModelScene);
    }, () => { if (current) showPhotos(); });
    return () => { current = false; };
  }, [active, Scene]);

  function toggle() {
    setActive(!active);
    setFailed(false);
    setDrawn([]);
    setAngle(angles[0]);
  }

  function showPhotos() {
    setActive(false);
    setFailed(true);
  }

  return <section className="compare-three" aria-labelledby={heading}>
    <header className="compare-three-heading">
      <div>
        <h2 id={heading}>{vi ? "Hai xe, cùng góc nhìn" : "Two bikes, one angle"}</h2>
        <p>{vi ? "Mỗi mẫu 3D được căn riêng, không dùng để so kích thước thực." : "The models are framed independently and aren’t shown to scale."}</p>
      </div>
      <Button onClick={toggle} aria-pressed={active && !failed}>{vi ? "Góc nhìn 3D" : "3D view"}</Button>
    </header>
    <div className="compare-three-controls">
      {ready && <div role="group" aria-label={vi ? "Góc nhìn chung" : "Shared viewing angle"}>
        {angles.map((option) => <Button key={option.orbit} variant={angle === option ? "default" : "outline"} aria-pressed={angle === option} onClick={() => setAngle(option)}>{option[locale]}</Button>)}
      </div>}
      <p role="status">{failed ? (vi ? "Không tải được 3D. Bạn vẫn có thể xem ảnh và bảng thông số." : "3D could not load. You can still use the photos and spec table.")
        : active && !ready ? (vi ? "Đang tải hai mẫu 3D…" : "Loading both 3D models…") : null}</p>
    </div>
    <div className="compare-three-grid">
      {bikes.map(({ slug, name }) => {
        const { note, source, url } = comparePair.find((entry) => entry.slug === slug)!;
        return <article key={slug}>
          <div className="compare-three-stage" data-ready={ready || undefined}>
            <img src={cutoutFile(slug, 440)} alt={name} hidden={ready} />
            {active && !failed && Scene && <Scene src={modelPath(slug)} orbit={angle.orbit} decay={0} asked
              className="compare-three-model" onLoad={() => setDrawn((previous) => previous.includes(slug) ? previous : [...previous, slug])}
              onError={showPhotos} />}
          </div>
          <div className="compare-three-note">
            <h3>{name}</h3>
            <p>{note[locale]}</p>
            <div className="compare-three-source">
              <a className="link" href={url}>{source}</a>
              <time dateTime="2026-12-15">{vi ? "15/12/2026" : "Dec 15, 2026"}</time>
            </div>
          </div>
        </article>;
      })}
    </div>
  </section>;
}
