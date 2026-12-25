import { useRef, useState } from "react";
import type { Locale } from "./api";
import { Input } from "./components/ui/input";
import { NativeSelect, NativeSelectOption } from "./components/ui/native-select";
import { TripCard, TripUnknown, type Seen } from "./delivery-trip";
import { WaitButton } from "./states";

const speeds = [1, 2, 5, 10, 30];

/** Runs the simulated delivery of one shipment. The parcel leaves by the rules of the ordinary dispatch, and only a person marks it delivered. */
export function TripDesk({ locale, path, shipment, seen, late, name, cashDue, busy, error, act }: {
  locale: Locale; path: string; shipment: { id: string; status: string; tracking: string | null }; seen?: Seen; late: boolean; name?: string; cashDue: boolean; busy: boolean; error: string; act: (action: string, body: object) => Promise<void>;
}) {
  const vi = locale === "vi";
  const latest = useRef(seen);
  latest.current = seen;
  // After a change the buttons wait for the new state: the old one names a revision that is gone.
  const [stale, setStale] = useState<Seen>();
  const row = seen?.deliveries.find((delivery) => delivery.shipment_id === shipment.id);
  const trip = row?.trip;
  const send = async (body: object) => { await act(`/shipments/${shipment.id}/trip`, body); setStale(latest.current); };
  const wait = !!seen && stale === seen;
  const steer = (action: string, more = {}) => void send({ action, revision: trip?.revision, ...more });
  const riding = trip?.state === "moving" || trip?.state === "paused";
  if (shipment.status === "shipped" && shipment.tracking && !trip) return <p className="trip-note">{vi ? "Kiện hàng đã có mã vận đơn nên không giao mô phỏng được." : "The parcel has a tracking number, so its delivery cannot be simulated."}</p>;
  return <>
    {seen && row ? <TripCard locale={locale} path={path} row={row} seen={seen} name={name} desk cashDue={cashDue} /> : <TripUnknown locale={locale} shipment={shipment} seen={seen} late={late} name={name} />}
    {riding && <div className="staff-actions" role="group" aria-label={vi ? "Điều khiển mô phỏng" : "Simulation controls"}>
      <WaitButton type="button" busy={busy} error={error} disabled={wait} onClick={() => steer(trip.state === "paused" ? "resume" : "pause")}>{trip.state === "paused" ? (vi ? "Đi tiếp" : "Resume") : (vi ? "Tạm dừng" : "Pause")}</WaitButton>
      <WaitButton type="button" busy={busy} error={error} variant="outline" disabled={wait} onClick={() => steer("next")}>{vi ? "Sang bước tiếp theo" : "Next step"}</WaitButton>
      <label>{vi ? "Tốc độ đi" : "Riding speed"}<NativeSelect value={trip.speed} disabled={busy || wait} onChange={(event) => steer("speed", { speed: Number(event.target.value) })}>
        {speeds.map((speed) => <NativeSelectOption key={speed} value={speed}>{speed === 1 ? (vi ? "Bình thường" : "Normal") : (vi ? `Nhanh gấp ${speed}` : `${speed} times faster`)}</NativeSelectOption>)}
      </NativeSelect></label>
    </div>}
    {(riding || trip?.state === "arrived") && <form className="staff-actions" onSubmit={(event) => {
      event.preventDefault();
      steer("fail", { reason: new FormData(event.currentTarget).get("reason") });
    }}>
      <div className="grid gap-1"><label>{vi ? "Lý do giao hụt" : "Reason for the failed attempt"}<Input name="reason" required maxLength={500} pattern=".*\S.*" aria-describedby={`trip-reason-${shipment.id}`} /></label>
      <small id={`trip-reason-${shipment.id}`}>{vi ? "Khách sẽ thấy lý do này." : "The customer sees this reason."}</small></div>
      <WaitButton type="submit" busy={busy} error={error} variant="outline" disabled={wait}>{vi ? "Ghi nhận giao hụt" : "Record failed attempt"}</WaitButton>
    </form>}
    {(shipment.status === "preparing" || trip?.state === "failed") && (cashDue ? <p className="trip-note">{vi ? "Đơn trả tiền mặt không giao mô phỏng được, vì chưa có trang nào ghi nhận tiền thu khi giao." : "The delivery of a cash order cannot be simulated: no page can record the cash taken at the door."}</p> : <form className="staff-actions" onSubmit={(event) => {
      event.preventDefault();
      void send({ action: "start", pace: new FormData(event.currentTarget).get("pace") });
    }}>
      <label>{vi ? "Tốc độ mô phỏng" : "Simulation pace"}<NativeSelect name="pace" defaultValue="demo">
        <NativeSelectOption value="demo">{vi ? "Trình diễn, khoảng 2 phút" : "Demo, about 2 minutes"}</NativeSelectOption>
        <NativeSelectOption value="real">{vi ? "Như thật, 30 đến 60 phút" : "True to life, 30 to 60 minutes"}</NativeSelectOption>
      </NativeSelect></label>
      <WaitButton type="submit" busy={busy} error={error} disabled={wait}>{trip ? (vi ? "Giao lại (mô phỏng)" : "Deliver again (simulated)") : (vi ? "Bắt đầu giao (mô phỏng)" : "Start simulated delivery")}</WaitButton>
    </form>)}
  </>;
}
