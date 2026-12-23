import { useRef, useState } from "react";
import type { Locale } from "./api";
import { Button } from "./components/ui/button";
import { Input } from "./components/ui/input";
import { NativeSelect, NativeSelectOption } from "./components/ui/native-select";
import { TripCard, useTrips, type Seen } from "./delivery-trip";

const speeds = [1, 2, 5, 10, 30];

/** Runs the simulated delivery of one shipment. The parcel leaves by the ordinary dispatch, and only a person marks it delivered. */
export function TripDesk({ locale, path, shipmentId, busy, act }: {
  locale: Locale; path: string; shipmentId: string; busy: boolean; act: (action: string, body: object) => Promise<void>;
}) {
  const vi = locale === "vi";
  const { seen, late, refresh } = useTrips(path);
  const latest = useRef(seen);
  latest.current = seen;
  // After a change the buttons wait for the new state: the old one names a revision that is gone.
  const [stale, setStale] = useState<Seen>();
  const row = seen?.deliveries.find((delivery) => delivery.shipment_id === shipmentId);
  if (!seen || !row) return null;
  const { trip } = row;
  const send = async (body: object) => { await act(`/shipments/${shipmentId}/trip`, body); setStale(latest.current); refresh(); };
  const wait = busy || stale === seen;
  const steer = (action: string, more = {}) => void send({ action, revision: trip?.revision, ...more });
  const riding = trip?.state === "moving" || trip?.state === "paused";
  return <>
    {trip && <TripCard locale={locale} path={path} row={row} seen={seen} late={late} />}
    {riding && <div className="staff-actions" role="group" aria-label={vi ? "Điều khiển mô phỏng" : "Simulation controls"}>
      <Button type="button" disabled={wait} onClick={() => steer(trip.state === "paused" ? "resume" : "pause")}>{trip.state === "paused" ? (vi ? "Đi tiếp" : "Resume") : (vi ? "Tạm dừng" : "Pause")}</Button>
      <Button type="button" variant="outline" disabled={wait} onClick={() => steer("next")}>{vi ? "Sang bước tiếp theo" : "Next step"}</Button>
      <label>{vi ? "Tốc độ đi" : "Riding speed"}<NativeSelect value={trip.speed} disabled={wait} onChange={(event) => steer("speed", { speed: Number(event.target.value) })}>
        {speeds.map((speed) => <NativeSelectOption key={speed} value={speed}>{speed === 1 ? (vi ? "Bình thường" : "Normal") : (vi ? `Nhanh gấp ${speed}` : `${speed} times faster`)}</NativeSelectOption>)}
      </NativeSelect></label>
    </div>}
    {(riding || trip?.state === "arrived") && <form className="staff-actions" onSubmit={(event) => {
      event.preventDefault();
      steer("fail", { reason: new FormData(event.currentTarget).get("reason") });
    }}>
      <div className="grid gap-1"><label>{vi ? "Lý do giao hụt" : "Reason for the failed attempt"}<Input name="reason" required maxLength={500} pattern=".*\S.*" aria-describedby={`trip-reason-${shipmentId}`} /></label>
      <small id={`trip-reason-${shipmentId}`}>{vi ? "Khách sẽ thấy lý do này." : "The customer sees this reason."}</small></div>
      <Button type="submit" variant="outline" disabled={wait}>{vi ? "Ghi nhận giao hụt" : "Record failed attempt"}</Button>
    </form>}
    {(!trip || trip.state === "failed") && <form className="staff-actions" onSubmit={(event) => {
      event.preventDefault();
      void send({ action: "start", pace: new FormData(event.currentTarget).get("pace") });
    }}>
      <label>{vi ? "Tốc độ mô phỏng" : "Simulation pace"}<NativeSelect name="pace" defaultValue="demo">
        <NativeSelectOption value="demo">{vi ? "Trình diễn, khoảng 2 phút" : "Demo, about 2 minutes"}</NativeSelectOption>
        <NativeSelectOption value="real">{vi ? "Như thật, 30 đến 60 phút" : "True to life, 30 to 60 minutes"}</NativeSelectOption>
      </NativeSelect></label>
      <Button type="submit" disabled={wait}>{trip ? (vi ? "Giao lại (mô phỏng)" : "Deliver again (simulated)") : (vi ? "Bắt đầu giao (mô phỏng)" : "Start simulated delivery")}</Button>
    </form>}
  </>;
}
