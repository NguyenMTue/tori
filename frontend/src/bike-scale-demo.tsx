import type { BikeMedia, Locale } from "./api";
import { Viewer } from "./media";
import { usePageTitle } from "./page-title";

const media: BikeMedia = {
  glb_path: "/pilot/road.glb",
  poster_path: "/pilot/road-poster.webp",
  angle_paths: ["/pilot/road-side.webp"],
  reference_size: null,
};

export function BikeScaleDemo({ locale }: { locale: Locale }) {
  const vi = locale === "vi";
  const name = vi ? "Xe đạp đường trường mẫu" : "Road bike scale demo";
  const quickLook = /\biPhone\b/.test(navigator.userAgent) && document.createElement("a").relList.supports("ar");
  usePageTitle(name);
  return <>
    <h1>{name}</h1>
    <p>{vi ? "Đây là xe mẫu không thương hiệu, không phải mẫu xe đang bán." : "This is an unbranded demonstration bike, not a model for sale."}</p>
    {quickLook && <figure>
      <a href="/pilot/road.usdz#allowsContentScaling=0" rel="ar">
        <img src="/pilot/road-poster-640.webp" width={160} height={100} alt={vi ? "Xem xe mẫu bằng AR trên iPhone" : "View the demo bike in AR on iPhone"} />
      </a>
      <figcaption>{vi ? "Chạm vào ảnh để xem xe mẫu ở kích thước thật bằng AR." : "Tap the image to see the demo bike at full scale in AR."}</figcaption>
    </figure>}
    <Viewer media={media} name={name} locale={locale} />
  </>;
}
