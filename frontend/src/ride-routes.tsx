import { lazy, Suspense, useCallback, useId, useMemo, useState, useSyncExternalStore } from "react";
import { Link } from "react-router";
import type { Locale } from "./api";
import { Button } from "./components/ui/button";
import { MapBoundary, onTheme } from "./delivery-trip";
import { gpx, kilometres, minutes, rideRoad, rides, warning, type Ride } from "./rides";
import "./stores.css";

const TripMap = lazy(() => import("./trip-map"));
const noShare = () => 0;

function RideCard({ ride, locale }: { ride: Ride; locale: Locale }) {
  const vi = locale === "vi";
  const title = useId();
  const [map, setMap] = useState(false);
  const [broken, setBroken] = useState(false);
  const theme = useSyncExternalStore(onTheme, () => document.documentElement.dataset.theme);
  const fail = useCallback(() => { setMap(false); setBroken(true); }, []);
  const name = ride.name[locale];
  // One object for as long as the map is open: a new one would move the view back to its start.
  const road = useMemo(() => rideRoad(ride), [ride]);
  const length = new Intl.NumberFormat(vi ? "vi-VN" : "en-GB", { maximumFractionDigits: 1, minimumFractionDigits: 1 }).format(kilometres(ride));
  return <article className="store-card" aria-labelledby={title}>
    <h2 id={title}>{name}</h2>
    <dl className="store-hours">{[
      [vi ? "Chiều dài" : "Length", `${length} km`],
      [vi ? "Thời gian đạp" : "Riding time", vi ? `khoảng ${minutes(ride)} phút` : `about ${minutes(ride)} minutes`],
      [vi ? "Đi qua" : "Passes", ride.via[locale]],
      [vi ? "Loại đường" : "Roads", ride.surface[locale]],
      [vi ? "Xe phù hợp" : "Suits", ride.bike[locale]],
    ].map(([term, fact]) => <div key={term}><dt><strong>{term}</strong></dt><dd>{fact}</dd></div>)}</dl>
    {map && <div className="trip"><div className="trip-view" data-map><MapBoundary onFail={fail}><Suspense fallback={<p role="status">{vi ? "Đang mở bản đồ…" : "Opening the map…"}</p>}>
      <TripMap key={`${locale}:${theme}`} locale={locale} road={road} share={noShare} stand={0} tilted={false} store={vi ? "Cửa hàng Tori" : "Tori store"} title={vi ? `Bản đồ cung đường ${name}` : `Map of the ride ${name}`} onFail={fail} />
    </Suspense></MapBoundary></div></div>}
    {broken && <p role="alert">{vi ? "Không mở được bản đồ. Bạn vẫn tải được tệp GPX." : "The map could not open. You can still download the GPX file."}</p>}
    <div className="toolbar">
      <Button variant="outline" aria-expanded={map} aria-describedby={title} onClick={() => { setBroken(false); setMap(!map); }}>{map ? (vi ? "Đóng bản đồ" : "Close map") : vi ? "Xem bản đồ" : "View map"}</Button>
      <a className="link" href={`data:application/gpx+xml;charset=utf-8,${encodeURIComponent(gpx(ride, locale))}`} download={`tori-${ride.id}.gpx`} aria-describedby={title}>{vi ? "Tải tệp GPX" : "Download GPX"}</a>
      <Link className="link" to="/test-ride?store=hcmc" aria-describedby={title}>{vi ? "Đặt lịch thử xe tại đây" : "Book a test ride here"}</Link>
    </div>
  </article>;
}

export function RideRoutes({ locale }: { locale: Locale }) {
  const vi = locale === "vi";
  return <>
    <h1>{vi ? "Cung đường đạp thử" : "Sample rides"}</h1>
    <p>{vi ? "Các vòng đạp xuất phát và kết thúc tại cửa hàng Tori TP. Hồ Chí Minh. Vị trí cửa hàng là mô phỏng cho đồ án môn học." : "Loops that start and end at the Tori store in Ho Chi Minh City. The store's position is simulated for coursework."}</p>
    <p><strong>{warning[locale]}</strong></p>
    <div className="store-cards">{rides.map((ride) => <RideCard key={ride.id} ride={ride} locale={locale} />)}</div>
    <p>{vi ? "Đường vẽ từ dữ liệu bản đồ " : "Lines drawn from map data "}<a className="link" href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">© OpenStreetMap contributors</a> (ODbL).</p>
  </>;
}
