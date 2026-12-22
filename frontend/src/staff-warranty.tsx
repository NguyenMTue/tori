import { useEffect, useState, type FormEvent } from "react";
import { ShopApiError, shopRequest } from "./api";
import type { Locale } from "./api";
import { Button } from "./components/ui/button";
import { Input } from "./components/ui/input";
import type { Unit } from "./warranty";

type StaffUnit = Unit & { can_record_serial: boolean };

const failures: Record<string, [string, string]> = {
  serial_taken: ["Số khung này đã thuộc về một xe khác cùng hãng.", "This serial already belongs to another bike of the brand."],
  serial_changed: ["Số khung vừa được người khác sửa. Hãy xem lại.", "Someone else just changed this serial. Check it again."],
};

export function StaffWarranty({ path, order, locale }: { path: string; order: object; locale: Locale }) {
  const vi = locale === "vi";
  const [units, setUnits] = useState<StaffUnit[]>([]);
  const [version, setVersion] = useState(0);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  useEffect(() => {
    let active = true;
    void shopRequest<StaffUnit[]>(`${path}/warranty`).then((loaded) => { if (active) setUnits(loaded); },
      () => { if (active) setNotice(vi ? "Không tải được thông tin bảo hành." : "Could not load the warranty details."); });
    return () => { active = false; };
  }, [path, order, version, vi]);

  async function send(action: string, method: string, body: object) {
    setBusy(true);
    setNotice("");
    try {
      await shopRequest(`${path}${action}`, method, body);
      setNotice(vi ? "Đã lưu." : "Saved.");
    } catch (error) {
      const text = error instanceof ShopApiError ? failures[error.code ?? ""] ?? (error.status === 422 ? ["Hãy kiểm tra lại nội dung đã nhập.", "Check what you entered."] : undefined) : undefined;
      setNotice(text ? text[vi ? 0 : 1] : vi ? "Không thể xác nhận thay đổi. Hãy tải lại đơn." : "Could not confirm the change. Reload the order.");
    } finally {
      setVersion((current) => current + 1);
      setBusy(false);
    }
  }

  function saveSerial(event: FormEvent<HTMLFormElement>, unit: StaffUnit) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    void send(`/units/${unit.unit_id}/serial`, "PUT", { serial: form.get("serial"), previous: unit.serial, reason: form.get("reason") });
  }

  const bikes = units.filter((unit) => unit.can_record_serial || unit.serial);
  if (!bikes.length && !notice) return null;
  return <section className="admin-panel">
    <h2>{vi ? "Số khung" : "Frame serial"}</h2>
    <p role="status">{notice}</p>
    {bikes.map((unit) => <div key={unit.unit_id}>
      <p><strong>{unit.name}</strong> · {unit.size} · #{unit.ordinal} · {unit.serial ?? (vi ? "chưa ghi nhận" : "not recorded")}</p>
      {unit.can_record_serial && <form key={unit.serial} className="bike-item" onSubmit={(event) => saveSerial(event, unit)}>
        <label>{vi ? "Số khung trên xe" : "Serial on the frame"}<Input name="serial" required minLength={3} maxLength={60} autoComplete="off" autoCapitalize="characters" /></label>
        {unit.serial && <label>{vi ? "Lý do sửa" : "Reason for the correction"}<Input name="reason" required maxLength={500} /></label>}
        <Button type="submit" disabled={busy}>{unit.serial ? vi ? "Sửa số khung" : "Correct serial" : vi ? "Lưu số khung" : "Save serial"}</Button>
      </form>}
    </div>)}
  </section>;
}
