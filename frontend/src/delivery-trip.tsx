import { Component, lazy, Suspense, useCallback, useEffect, useRef, useState, useSyncExternalStore, type ReactNode } from "react";
import { shopRequest, type Locale } from "./api";
import { Button } from "./components/ui/button";
import { Courier } from "./courier";
import type { Point, Road } from "./trip-road";
import "./trip.css";

const TripMap = lazy(() => import("./trip-map"));

export type Trip = {
  id: string; attempt: number; pace: "demo" | "real"; state: "moving" | "paused" | "arrived" | "failed" | "delivered" | "returning";
  step: "left" | "on_way" | "near" | "arrived"; steps: { step: Trip["step"]; at: string | null }[];
  fraction: number; rate: number; remaining_seconds: number; position: Point | null; speed: number; failed_at: string | null; failed_reason: string | null; revision: number;
};
export type Delivery = { shipment_id: string; store_id: number; status: string; promised_on: string; delivered_at: string | null; place: string | null; trip: Trip | null };
type Answer = { server_time: string; deliveries: Delivery[] };
/** `at` is this browser's own clock, so a wrong wall clock never moves the parcel. */
export type Seen = Answer & { at: number };

const copy = {
  vi: {
    label: "Giao hàng mô phỏng", honest: "Đây là mô phỏng cho bài học. Không có hãng vận chuyển nào và không có hàng thật trên đường.",
    preparing: "Cửa hàng đang chuẩn bị", promised: "Dự kiến giao", left: "Vừa rời cửa hàng", on_way: "Đang tới", near: "Sắp đến nơi", paused: "Đang tạm dừng", arrived: "Đã tới nơi", waiting: "Nhân viên xác nhận sau khi bạn nhận hàng.",
    failed: "Lần giao này chưa thành công", delivered: "Đã giao", returning: "Kiện hàng đang về cửa hàng", still: "còn khoảng", expected: "Dự kiến tới lúc", to: "đến", reason: "Lý do", attempt: "Lần giao thứ",
    steps: { preparing: "Đang chuẩn bị", left: "Đã rời cửa hàng", on_way: "Đang giao", near: "Sắp đến nơi", delivered: "Đã giao" }, done: "đã xong",
    tilt: "Xem 3D", flat: "Xem từ trên xuống", drawn: "Xem đường vẽ", map: "Xem bản đồ", stop: "Dừng chuyển động", go: "Cho chuyển động", loading: "Đang mở bản đồ…",
    about: (place: string) => `Điểm đến trên bản đồ là khoảng giữa ${place}, không phải địa chỉ của bạn. Vị trí cửa hàng cũng chỉ là ước chừng.`, far: "Bản đồ chỉ có cho nội thành Hà Nội và TP. Hồ Chí Minh, nên đây là đường vẽ minh họa.", broken: "Không mở được bản đồ, nên đây là đường vẽ minh họa. Các bước bên cạnh vẫn đúng.",
    store: "Cửa hàng Tori", target: (place: string | null) => place ? `Khoảng ${place}` : "Nơi nhận", picture: "Hình vẽ chim Tori trên đường giao hàng mô phỏng", late: "Mất kết nối. Đang thử lại.",
  },
  en: {
    label: "Simulated delivery", honest: "This is a simulation for a course. There is no carrier and no real parcel on the road.",
    preparing: "The store is preparing it", promised: "Estimated delivery", left: "Just left the store", on_way: "On its way", near: "Almost there", paused: "Paused", arrived: "At the destination", waiting: "Staff confirm once you have received it.",
    failed: "This attempt did not succeed", delivered: "Delivered", returning: "The parcel is going back to the store", still: "about", expected: "Expected at", to: "to", reason: "Reason", attempt: "Attempt",
    steps: { preparing: "Preparing", left: "Left the store", on_way: "On its way", near: "Almost there", delivered: "Delivered" }, done: "done",
    tilt: "View in 3D", flat: "View from above", drawn: "View drawn road", map: "View map", stop: "Stop motion", go: "Allow motion", loading: "Opening the map…",
    about: (place: string) => `The destination on the map is roughly the middle of ${place}, not your address. The store's position is approximate too.`, far: "The map covers only the inner areas of Hanoi and Ho Chi Minh City, so this is a drawing.", broken: "The map could not open, so this is a drawing. The steps beside it are still correct.",
    store: "Tori store", target: (place: string | null) => place ? `Around ${place}` : "Destination", picture: "Drawing of the Tori bird on the simulated delivery road", late: "Connection lost. Trying again.",
  },
};
// Where the marker stands when it does not move: at the start of its step.
const stepShare = { left: 0, on_way: .08, near: .85, arrived: 1 };

const calm = matchMedia("(prefers-reduced-motion: reduce)");
const onCalm = (tell: () => void) => { calm.addEventListener("change", tell); return () => calm.removeEventListener("change", tell); };
const onTheme = (tell: () => void) => {
  const watch = new MutationObserver(tell);
  watch.observe(document.documentElement, { attributeFilter: ["data-theme"] });
  return () => watch.disconnect();
};

/** Asks where the parcels are, every few seconds while one can still move and the page is in view. */
export function useTrips(path: string) {
  const [seen, setSeen] = useState<Seen>();
  const [late, setLate] = useState(false);
  const [version, setVersion] = useState(0);
  const refresh = useCallback(() => setVersion((value) => value + 1), []);
  useEffect(() => {
    let timer = 0, ended = false;
    const ask = async () => {
      window.clearTimeout(timer);
      if (document.hidden) return;
      let wait = 5000;
      try {
        const answer = await shopRequest<Answer>(`${path}/trips`);
        if (ended) return;
        setSeen({ ...answer, at: performance.now() });
        setLate(false);
        if (!answer.deliveries.some((row) => row.status === "preparing" || row.status === "shipped")) return;
        if (!answer.deliveries.some((row) => row.status === "shipped")) wait = 10_000;
      } catch {
        if (ended) return;
        setLate(true);
        wait = 10_000;
      }
      timer = window.setTimeout(ask, wait);
    };
    const wake = () => { if (!document.hidden) void ask(); };
    void ask();
    document.addEventListener("visibilitychange", wake);
    return () => { ended = true; window.clearTimeout(timer); document.removeEventListener("visibilitychange", wake); };
  }, [path, version]);
  return { seen, late, refresh };
}

class MapBoundary extends Component<{ onFail: () => void; children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  componentDidCatch() { this.props.onFail(); }
  render() { return this.state.failed ? null : this.props.children; }
}

function left(seconds: number, locale: Locale) {
  const unit = seconds < 90 ? "second" : "minute";
  return new Intl.NumberFormat(locale === "vi" ? "vi-VN" : "en-US", { style: "unit", unit, unitDisplay: "long" }).format(unit === "second" ? Math.max(10, Math.ceil(seconds / 10) * 10) : Math.ceil(seconds / 60));
}

function DrawnRoad({ share, moving, label, store, target }: { share: number; moving: boolean; label: string; store: string; target: string }) {
  // Two curves of the same width; a point of each is plain arithmetic, so no path has to be measured.
  const at = 60 + share * 480, half = at < 300 ? 0 : 1, t = at / 300 - half;
  const [a, b, c] = half ? [320, 390, 290] : [330, 250, 320];
  const y = (1 - t) ** 2 * a + 2 * t * (1 - t) * b + t * t * c;
  return <div className="trip-drawn" role="img" aria-label={label}>
    <svg viewBox="0 100 600 400" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
      <g className="trip-houses"><path d="M60 270h50v-90h-50zM118 262h34v-130h-34zM430 290h44V170h-44zM482 286h60V210h-60z" /></g>
      <g className="trip-trees"><circle cx="232" cy="255" r="24" /><circle cx="392" cy="272" r="18" /></g>
      <path className="trip-ground" d="M0 330Q150 250 300 320T600 290V600H0Z" /><path className="trip-lane" d="M0 352Q150 272 300 342T600 312" />
      <text x="24" y="420">{store}</text><text x="576" y="420" textAnchor="end">{target}</text>
      <g className="trip-bird" data-moving={moving || undefined} style={{ transform: `translate(${at - 48}px, ${y - 72}px)` }}><svg width="96" height="96"><Courier /></svg></g>
    </svg>
  </div>;
}

export function TripCard({ locale, path, row, seen, late }: { locale: Locale; path: string; row: Delivery; seen: Seen; late: boolean }) {
  const text = copy[locale];
  const { trip } = row;
  const still = useSyncExternalStore(onCalm, () => calm.matches);
  const theme = useSyncExternalStore(onTheme, () => document.documentElement.dataset.theme);
  const [motionChoice, setMotion] = useState<boolean>();
  const [viewChoice, setView] = useState<"map" | "road">();
  const [tilted, setTilted] = useState(false);
  const [broken, setBroken] = useState(false);
  const [road, setRoad] = useState<Road>();
  const motion = motionChoice ?? !still;
  const view = broken || !trip?.position ? "road" : viewChoice ?? (still ? "road" : "map");
  const tripId = trip?.position ? trip.id : undefined;
  useEffect(() => {
    if (!tripId || view !== "map") return;
    let active = true;
    void shopRequest<Road>(`${path}/trips/${tripId}/road`).then((found) => { if (active) setRoad(found); }, () => { if (active) setBroken(true); });
    return () => { active = false; };
  }, [path, tripId, view]);
  const fail = useCallback(() => setBroken(true), []);

  const latest = useRef({ trip, at: seen.at, motion });
  latest.current = { trip, at: seen.at, motion };
  const share = useCallback(() => {
    const { trip: now, at, motion: moves } = latest.current;
    if (!now) return 0;
    if (!moves) return now.state === "delivered" ? 1 : stepShare[now.step];
    return Math.min(1, now.fraction + now.rate * (performance.now() - at) / 1000);
  }, []);

  const clock = (value: string | number) => new Intl.DateTimeFormat(locale === "vi" ? "vi-VN" : "en-US", { hour: "2-digit", minute: "2-digit", timeZone: "Asia/Ho_Chi_Minh" }).format(new Date(value));
  const target = text.target(row.place);
  const headline = !trip ? text.preparing : trip.state === "moving" ? text[trip.step] : text[trip.state];
  const arrives = trip?.state === "moving" ? Date.parse(seen.server_time) + trip.remaining_seconds * 1000 : undefined;
  const times: Record<string, string | null | undefined> = { ...Object.fromEntries(trip?.steps.map(({ step, at }) => [step, at]) ?? []), delivered: row.delivered_at };
  const steps = Object.entries(text.steps);
  const current = !trip ? 0 : row.status === "delivered" ? steps.length - 1 : { left: 1, on_way: 2, near: 3, arrived: 3 }[trip.step];
  const moving = motion && !!trip?.rate;

  return <section className="trip" aria-label={text.label} data-map={!!trip || undefined}>
    {trip && <div className="trip-view">
      {view === "map" ? <MapBoundary onFail={fail}><Suspense fallback={<p role="status">{text.loading}</p>}>
        {road ? <TripMap key={`${trip.id}:${locale}:${theme}`} locale={locale} road={road} share={share} moving={moving} tilted={tilted} store={text.store} target={target} onFail={fail} /> : <p role="status">{text.loading}</p>}
      </Suspense></MapBoundary> : <DrawnRoad share={share()} moving={moving} label={text.picture} store={text.store} target={target} />}
    </div>}
    <div className="trip-text">
      <span className="trip-label">{text.label}</span>
      <h2>{headline}{trip?.state === "moving" && <>, {text.still} {left(trip.remaining_seconds, locale)}</>}</h2>
      {/* Spoken once for each step, not for every minute that passes. */}
      <p className="sr-only" role="status">{headline}</p>
      {!trip && <p>{text.promised}: {row.promised_on}</p>}
      {arrives && <p>{text.expected} {clock(arrives)}{trip?.pace === "real" && ` ${text.to} ${clock(arrives + 15 * 60_000)}`}</p>}
      {trip?.state === "arrived" && <p>{text.waiting}</p>}
      {trip?.failed_reason && <p>{text.reason}: {trip.failed_reason}</p>}
      {trip && trip.attempt > 1 && <p>{text.attempt} {trip.attempt}</p>}
      <ol className="trip-steps">{steps.map(([step, label], index) => <li key={step} aria-current={index === current ? "step" : undefined} data-done={index < current || undefined}>
        <span>{label}{index < current && <span className="sr-only"> ({text.done})</span>}</span>{times[step] && <time dateTime={times[step]}>{clock(times[step])}</time>}
      </li>)}</ol>
      {late && <p role="alert">{text.late}</p>}
      {trip && <div className="toolbar">
        {view === "map" && <Button type="button" onClick={() => setTilted(!tilted)}>{tilted ? text.flat : text.tilt}</Button>}
        {trip.position && <Button type="button" variant="outline" onClick={() => { setBroken(false); setView(view === "map" ? "road" : "map"); }}>{view === "map" ? text.drawn : text.map}</Button>}
        {trip.state === "moving" && <Button type="button" variant="outline" onClick={() => setMotion(!motion)}>{motion ? text.stop : text.go}</Button>}
      </div>}
      <p className="trip-note">{text.honest}{trip && ` ${broken ? text.broken : trip.position && row.place ? text.about(row.place) : text.far}`}</p>
    </div>
  </section>;
}

/** The parcels of one order that the store sends as a simulated delivery. Nothing shows when there are none. */
export function DeliveryTrips({ locale, path, onChange }: { locale: Locale; path: string; onChange: () => void }) {
  const { seen, late } = useTrips(path);
  const states = seen?.deliveries.map((row) => row.status).join();
  const before = useRef<string>(undefined);
  useEffect(() => {
    if (before.current !== undefined && states !== undefined && before.current !== states) onChange();
    if (states !== undefined) before.current = states;
  }, [states, onChange]);
  return seen?.deliveries.map((row) => <TripCard key={row.shipment_id} locale={locale} path={path} row={row} seen={seen} late={late} />);
}
