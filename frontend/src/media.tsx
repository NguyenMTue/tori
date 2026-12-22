import { createElement, useState, type ComponentProps, type CSSProperties, type ReactNode } from "react";
import type { BikeDetail, BikeMedia, Locale } from "./api";
import { cutouts, finishCutout, sameFinish, type Cutout } from "./cutouts";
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
export function ProductPhoto({ slug, path, name, locale, sizes, ...image }: {
  slug: string; path?: string | null; name: string; locale: Locale; sizes?: string;
} & Pick<ComponentProps<"img">, "style" | "loading" | "fetchPriority">) {
  const [failed, setFailed] = useState<string[]>([]);
  const cutout = cutouts[slug];
  const source = `/cutouts/${slug}`;
  const fail = (key: string) => () => setFailed((known) => [...known, key]);
  if (cutout && !failed.includes(slug)) return <img className="cutout" src={`${source}.webp`} width={cutout.w} height={cutout.h}
    srcSet={cutout.ground ? `${source}-280.webp 280w, ${source}-600.webp 600w${cutout.w > 600 ? `, ${source}.webp ${cutout.w}w` : ""}` : undefined}
    sizes={cutout.ground ? sizes : undefined} alt={name} onError={fail(slug)} {...image} />;
  return <span className="photo-disc" style={image.style}>
    {path && !failed.includes(path) ? <Poster path={path} name={name} locale={locale} onError={fail(path)} />
      : <span className="no-photo">{locale === "vi" ? "Chưa có ảnh" : "No photo yet"}</span>}
  </span>;
}

const cutoutPath = /^\/cutouts\/(.+)\.webp$/;

/** A small copy of a photo, where its host offers one. */
function thumbnail(path: string) {
  const key = cutoutPath.exec(path)?.[1];
  if (key) return cutouts[key]?.ground ? `/cutouts/${key}-280.webp` : path;
  return path.replace(/(hstatic\.net\/.+)_(?:master|grande)(\.\w+)$/, "$1_compact$2")
    .replace(/\.1280\.1280\.jpg/, ".386.513.jpg")
    .replace(/w_\d+,h_\d+/, "w_200,h_113")
    .replace(/h_2000/, "h_160");
}

const viewLimit = 6;

/** The photos and 3D model of a product. With `stand` the photo stands free on a stage; without it, in a frame. */
export function Viewer({ media, name, locale, initialAngle = 0, transitionName, gear = false, stand, children }: {
  media?: BikeMedia; name: string; locale: Locale; initialAngle?: number; transitionName?: string; gear?: boolean;
  stand?: (cutout: Cutout) => CSSProperties; children?: ReactNode;
}) {
  const [chosen, setChosen] = useState<string>();
  const [failed, setFailed] = useState<string[]>([]);
  const [everyView, setEveryView] = useState(false);
  const [mode, setMode] = useState<"poster" | "loading" | "model" | "error">("poster");
  const [loaded, setLoaded] = useState(false);
  const [rotation, setRotation] = useState(0);
  const vi = locale === "vi";
  // A photo that does not load leaves the row, so nobody meets a broken picture.
  const angles = media ? [media.poster_path, ...media.angle_paths].filter((path) => !failed.includes(path)) : [];
  const poster = chosen && angles.includes(chosen) ? chosen : angles[initialAngle] ?? angles[0];
  const angle = angles.indexOf(poster);
  const viewingModel = mode === "loading" || mode === "model";
  const cutoutKey = cutoutPath.exec(poster ?? "")?.[1];
  const cutout = cutoutKey ? cutouts[cutoutKey] : undefined;
  const fail = (path: string) => () => setFailed((known) => [...known, path]);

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

  function still(path: string) {
    setChosen(path);
    setRotation(0);
    setLoaded(false);
    setMode("poster");
  }

  return <section className="viewer" data-free={!!stand || undefined} aria-label={gear ? (vi ? "Hình ảnh sản phẩm" : "Product media") : (vi ? "Hình ảnh xe" : "Bike media")}>
    <div className="stage product-stage">
      <div className="product-still" data-hidden={loaded || undefined} style={{ viewTransitionName: transitionName }}>
        {!poster ? <div className="no-photo">{gear ? (vi ? "Chưa có ảnh sản phẩm" : "Photo unavailable") : (vi ? "Chưa có ảnh xe" : "Photo unavailable")}</div>
          : cutout && stand ? <img key={poster} className="cutout" src={poster} width={cutout.w} height={cutout.h} style={stand(cutout)}
            srcSet={cutout.ground ? `/cutouts/${cutoutKey}-600.webp 600w, ${poster} ${cutout.w}w` : undefined}
            sizes={cutout.ground ? "(max-width: 1100px) 94vw, 54vw" : undefined} alt={name} fetchPriority="high" onError={fail(poster)} />
          : <Poster path={poster} name={name} locale={locale} eager onError={fail(poster)} />}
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
      {media?.glb_path && (!viewingModel || angles.length === 1) && <Button variant="outline" className="stage-action" onClick={() => viewingModel ? still(poster) : void open()}>
        {viewingModel ? (vi ? (gear ? "Quay lại ảnh sản phẩm" : "Quay lại ảnh xe") : "Back to photo") : (vi ? "Mở mô hình 3D" : "Open 3D viewer")}
      </Button>}
    </div>
    {media && <div className="toolbar media-controls">
      {angles.length > 1 && <ToggleGroup aria-label={vi ? "Góc nhìn" : "Photo views"}
        value={mode === "poster" ? [poster] : []}
        onValueChange={([value]) => { if (value !== undefined) still(value); }}>
        {(everyView ? angles : angles.slice(0, viewLimit)).map((path, index) => <ToggleGroupItem key={path} value={path} className="view-thumb"
          aria-label={index === 0 ? (vi ? "Góc chính" : "Main view") : index === 1 && media.id != null ? (vi ? "Góc ngang" : "Side view") : `${vi ? "Góc" : "View"} ${index + 1}`}>
          <img src={thumbnail(path)} alt="" width="56" height="56" loading="lazy" referrerPolicy="no-referrer" onError={fail(path)} />
        </ToggleGroupItem>)}
      </ToggleGroup>}
      {angles.length > viewLimit && <Button variant="outline" className="view-more" aria-expanded={everyView} onClick={() => setEveryView(!everyView)}
        aria-label={everyView ? (vi ? "Thu gọn ảnh" : "Show fewer photos") : (vi ? `Xem thêm ${angles.length - viewLimit} ảnh` : `Show ${angles.length - viewLimit} more photos`)}>
        {everyView ? "−" : `+${angles.length - viewLimit}`}
      </Button>}
      {loaded && <Button variant="outline" onClick={() => setRotation(rotation + 45)}>{vi ? "Xoay 45°" : "Rotate 45°"}</Button>}
      {media.reference_size && <small>{vi ? "Cỡ mô hình" : "Model size"} {media.reference_size}</small>}
    </div>}
    {viewingModel && !loaded && <p role="status">{vi ? "Đang tải mô hình…" : "Loading 3D model…"}</p>}
    {mode === "error" && <p role="status">{vi ? (gear ? "Không tải được mô hình 3D. Bạn vẫn có thể xem ảnh sản phẩm." : "Không tải được mô hình 3D. Bạn vẫn có thể xem ảnh xe.") : "The 3D model could not load. You can still browse the photos."}</p>}
  </section>;
}

/** The name of a photo without its size and upload marks: the catalogue lists one photo in several sizes. */
const photoName = (url: string) => url.split("?")[0].split("/").at(-1)!.replace(/_(master|grande)(?=\.)/, "").replace(/_[0-9a-f]{32}/g, "").replace(/__\d+\.\d+[\d.]*(?=\.jpg)/, "");

export function cataloguePhotos({ provenance }: BikeDetail, finish?: string | null): BikeMedia | undefined {
  const photos = provenance.photos;
  if (!Array.isArray(photos)) return;
  const urls = photos.filter(photo => typeof photo?.url === "string" && photo.url.startsWith("https://"))
    .sort((a, b) => Number(b.color === finish) - Number(a.color === finish))
    .map(photo => photo.url.replace(".386.513.", ".1280.1280."));
  const [poster_path, ...angle_paths] = urls.filter((url, index) => urls.findIndex((other) => photoName(other) === photoName(url)) === index);
  if (!poster_path) return;
  return { poster_path, angle_paths, glb_path: null, reference_size: null };
}

/**
 * The photos to show for the chosen colour, and the colour they show.
 * The cut-out leads; the maker's other photos follow when they show the same colour.
 */
export function finishPhotos(product: BikeDetail, finish?: string | null): { media?: BikeMedia; shown?: string } {
  const wanted = finish === "standard" ? undefined : finish;
  const key = finishCutout(product.slug, wanted) ?? (cutouts[product.slug] ? product.slug : undefined);
  const photos = cataloguePhotos(product, wanted);
  if (!key) return { media: photos };
  const single = new Set(product.variants.map((variant) => variant.finish)).size < 2;
  const others = sameFinish[key] ? [photos?.poster_path ?? "", ...photos?.angle_paths ?? []].filter((path) => sameFinish[key].test(path))
    : single ? photos?.angle_paths ?? [] : [];
  return {
    media: { poster_path: `/cutouts/${key}.webp`, angle_paths: others, glb_path: null, reference_size: null },
    shown: cutouts[key].finish,
  };
}

export function CataloguePhotoNotice({ locale }: { locale: Locale }) {
  return <p className="muted">{locale === "vi"
    ? "Ảnh tham khảo có thể khác màu bạn chọn."
    : "Reference photos may show a different finish."}</p>;
}
