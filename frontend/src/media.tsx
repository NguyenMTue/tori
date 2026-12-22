import { createElement, useState, type ComponentProps, type ReactNode } from "react";
import type { BikeDetail, BikeMedia, Locale } from "./api";
import { cutouts } from "./cutouts";
import { Button } from "./components/ui/button";
import { ToggleGroup, ToggleGroupItem } from "./components/ui/toggle-group";

export function Poster({ path, name, locale, eager = false, onError }: {
  path?: string; name: string; locale: Locale; eager?: boolean; onError?: () => void;
}) {
  if (!path) return <div className="no-photo">{locale === "vi" ? "Chưa có ảnh xe" : "Photo unavailable"}</div>;
  const srcSet = path.startsWith("/pilot/")
    ? `${path.replace(".webp", "-640.webp")} 640w, ${path} 1440w`
    : undefined;
  return <img className="poster" src={path} srcSet={srcSet} sizes="(max-width: 700px) 95vw, 60vw"
    width="1440" height="900" alt={name} referrerPolicy="no-referrer" loading={eager ? "eager" : "lazy"} fetchPriority={eager ? "high" : "auto"} onError={onError} />;
}

/** The cut-out photo of a product, or its catalogue photo on a white disc when there is no cut-out. */
export function ProductPhoto({ slug, path, name, locale, sizes, upload, ...image }: {
  slug: string; path?: string | null; name: string; locale: Locale; sizes?: string; upload?: boolean;
} & Pick<ComponentProps<"img">, "style" | "loading" | "fetchPriority">) {
  const [failed, setFailed] = useState<string[]>([]);
  // Where the layout does not depend on measured cut-out art, an admin's upload replaces it.
  const uploaded = upload && path?.startsWith("/api/") && !failed.includes(path);
  const cutout = uploaded ? undefined : cutouts[slug];
  const source = `/cutouts/${slug}`;
  const fail = (key: string) => () => setFailed((known) => [...known, key]);
  if (cutout && !failed.includes(slug)) return <img className="cutout" src={`${source}.webp`} width={cutout.w} height={cutout.h}
    srcSet={cutout.ground ? `${source}-280.webp 280w, ${source}-600.webp 600w${cutout.w > 600 ? `, ${source}.webp ${cutout.w}w` : ""}` : undefined}
    sizes={cutout.ground ? sizes : undefined} alt={name} onError={fail(slug)} {...image} />;
  return <span className="photo-disc" style={image.style}>
    <Poster path={path && !failed.includes(path) ? path : undefined} name={name} locale={locale} onError={path ? fail(path) : undefined} />
  </span>;
}

export function Viewer({ media, name, locale, initialAngle = 0, transitionName, gear = false, children }: {
  media?: BikeMedia; name: string; locale: Locale; initialAngle?: number; transitionName?: string; gear?: boolean; children?: ReactNode;
}) {
  const [angle, setAngle] = useState(initialAngle);
  const [mode, setMode] = useState<"poster" | "loading" | "model" | "error">("poster");
  const [loaded, setLoaded] = useState(false);
  const [rotation, setRotation] = useState(0);
  const vi = locale === "vi";
  const angles = media ? [media.poster_path, ...media.angle_paths] : [];
  const poster = angles[angle];
  const viewingModel = mode === "loading" || mode === "model";

  async function open() {
    setMode("loading");
    setRotation(0);
    try {
      await import("@google/model-viewer");
      setMode((current) => current === "loading" ? "model" : current);
    } catch {
      setMode((current) => current === "loading" ? "error" : current);
    }
  }

  function still(index: number) {
    setAngle(index);
    setRotation(0);
    setLoaded(false);
    setMode("poster");
  }

  return <section className="viewer" aria-label={gear ? (vi ? "Hình ảnh sản phẩm" : "Product media") : (vi ? "Hình ảnh xe" : "Bike media")}>
    <div className="stage product-stage">
      <div className="product-still" style={{ viewTransitionName: transitionName }}>
        {gear && !poster ? <div className="no-photo">{vi ? "Chưa có ảnh sản phẩm" : "Photo unavailable"}</div> : <Poster path={poster} name={media?.photo_alts?.[angle] ?? name} locale={locale} eager />}
      </div>
      {mode === "model" && media?.glb_path && createElement("model-viewer", {
        src: media.glb_path, alt: name, "camera-controls": true, "disable-zoom": true,
        "touch-action": "pan-y", "interaction-prompt": "none", "shadow-intensity": "1",
        "camera-orbit": `${(angle === 0 ? 72 : 90) + rotation}deg ${angle === 0 ? 78 : 90}deg auto`,
        "interpolation-decay": matchMedia("(prefers-reduced-motion: reduce)").matches ? "0" : "50",
        onload: () => setLoaded(true),
        onerror: () => { setLoaded(false); setMode("error"); },
        className: loaded ? "model loaded" : "model",
      }, children)}
      {media?.glb_path && (!viewingModel || angles.length === 1) && <Button variant="outline" className="stage-action" onClick={() => viewingModel ? still(0) : void open()}>
        {viewingModel ? (vi ? (gear ? "Quay lại ảnh sản phẩm" : "Quay lại ảnh xe") : "Back to photo") : (vi ? "Mở mô hình 3D" : "Open 3D viewer")}
      </Button>}
    </div>
    {media && <div className="toolbar media-controls">
      {angles.length > 1 && <ToggleGroup aria-label={vi ? "Góc nhìn" : "Photo views"}
        value={mode === "poster" ? [String(angle)] : []}
        onValueChange={([value]) => { if (value !== undefined) still(Number(value)); }}>
        {angles.map((path, index) => <ToggleGroupItem key={path} value={String(index)}>
          {index === 0 ? (vi ? "Góc chính" : "Main view") : index === 1 && media.id != null ? (vi ? "Góc ngang" : "Side view") : `${vi ? "Góc" : "View"} ${index + 1}`}
        </ToggleGroupItem>)}
      </ToggleGroup>}
      {loaded && <Button variant="outline" onClick={() => setRotation(rotation + 45)}>{vi ? "Xoay 45°" : "Rotate 45°"}</Button>}
      {media.reference_size && <small>{vi ? "Cỡ mô hình" : "Model size"} {media.reference_size}</small>}
    </div>}
    {viewingModel && !loaded && <p role="status">{vi ? "Đang tải mô hình…" : "Loading 3D model…"}</p>}
    {mode === "error" && <p role="status">{vi ? (gear ? "Không tải được mô hình 3D. Bạn vẫn có thể xem ảnh sản phẩm." : "Không tải được mô hình 3D. Bạn vẫn có thể xem ảnh xe.") : "The 3D model could not load. You can still browse the photos."}</p>}
  </section>;
}

export function cataloguePhotos({ provenance, photos: managed }: BikeDetail, finish?: string | null, reviewed?: BikeMedia | null): BikeMedia | undefined {
  if (managed?.length) {
    const [poster_path, ...angle_paths] = managed.map((photo) => photo.url);
    return { glb_path: null, reference_size: null, ...reviewed, poster_path, angle_paths, photo_alts: managed.map((photo) => photo.alt) };
  }
  if (reviewed) return reviewed;
  const photos = provenance.photos;
  if (!Array.isArray(photos)) return;
  const urls = photos.filter(photo => typeof photo?.url === "string" && photo.url.startsWith("/photos/"))
    .sort((a, b) => Number(b.color === finish) - Number(a.color === finish))
    .map(photo => photo.url);
  const [poster_path, ...angle_paths] = new Set(urls);
  if (!poster_path) return;
  return { poster_path, angle_paths, glb_path: null, reference_size: null };
}

export function CataloguePhotoNotice({ locale }: { locale: Locale }) {
  return <p className="muted">{locale === "vi"
    ? "Ảnh tham khảo có thể khác màu bạn chọn."
    : "Reference photos may show a different finish."}</p>;
}
