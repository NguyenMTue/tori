import type { Locale } from "./api";
import { Button } from "./components/ui/button";
import { NativeSelect, NativeSelectOption } from "./components/ui/native-select";
import { TripCard, useTrips } from "./delivery-trip";

/** Starts the simulated delivery of one shipment and follows it. The parcel leaves by the ordinary dispatch. */
export function TripDesk({ locale, path, shipmentId, busy, act }: {
  locale: Locale; path: string; shipmentId: string; busy: boolean; act: (action: string, body: object) => Promise<void>;
}) {
  const vi = locale === "vi";
  const { seen, late, refresh } = useTrips(path);
  const row = seen?.deliveries.find((delivery) => delivery.shipment_id === shipmentId);
  if (!seen || !row) return null;
  const send = async (body: object) => { await act(`/shipments/${shipmentId}/trip`, body); refresh(); };
  return <>
    {row.trip && <TripCard locale={locale} path={path} row={row} seen={seen} late={late} />}
    {!row.trip && <form className="staff-actions" onSubmit={(event) => {
      event.preventDefault();
      void send({ action: "start", pace: new FormData(event.currentTarget).get("pace") });
    }}>
      <label>{vi ? "Tốc độ mô phỏng" : "Simulation pace"}<NativeSelect name="pace" defaultValue="demo">
        <NativeSelectOption value="demo">{vi ? "Trình diễn, khoảng 2 phút" : "Demo, about 2 minutes"}</NativeSelectOption>
        <NativeSelectOption value="real">{vi ? "Như thật, 30 đến 60 phút" : "True to life, 30 to 60 minutes"}</NativeSelectOption>
      </NativeSelect></label>
      <Button type="submit" disabled={busy}>{vi ? "Bắt đầu giao (mô phỏng)" : "Start simulated delivery"}</Button>
    </form>}
  </>;
}
