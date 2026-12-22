import { useState, type FormEvent } from "react";
import type { Locale } from "./api";
import { Button } from "./components/ui/button";
import { Input } from "./components/ui/input";
import { request, RequestError, useAdminData } from "./staff-request";

type Rule = { revision: number; earn_vnd: number | null; redeem_vnd: number | null; expires_days: number | null };

export function AdminRewards({ locale }: { locale: Locale }) {
  const vi = locale === "vi";
  const path = "/admin/reward-rules";
  const { data, error, setData } = useAdminData<Rule[]>(path);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const current = data?.[0];
  const enabled = current?.earn_vnd != null;
  const earn = vi ? "Số đồng để tích 1 điểm" : "VND spent to earn one point";
  const redeem = vi ? "Số đồng giảm cho 1 điểm" : "VND discount per point";
  const expires = vi ? "Số ngày trước khi điểm hết hạn" : "Days until points expire";

  async function publish(terms: Omit<Rule, "revision">) {
    if (!data || busy) return;
    setBusy(true);
    setMessage("");
    try {
      const saved = await request<Rule>(path, {
        method: "POST", body: JSON.stringify({ revision: current?.revision ?? 0, ...terms }),
      });
      setData([saved, ...data]);
      setMessage(vi ? "Đã lưu phiên bản mới." : "New version saved.");
    } catch (failure) {
      if (failure instanceof RequestError && failure.status === 409) {
        setMessage(vi ? "Quy tắc đã thay đổi. Hãy tải lại trang." : "The rule changed. Reload the page.");
      } else {
        setMessage(vi ? "Không thể lưu quy tắc." : "Could not save the rule.");
      }
    } finally {
      setBusy(false);
    }
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const values = new FormData(event.currentTarget);
    void publish({ earn_vnd: Number(values.get("earn")), redeem_vnd: Number(values.get("redeem")), expires_days: Number(values.get("expires")) });
  }

  return <section className="staff-list">
    <h1>{vi ? "Điểm thưởng" : "Rewards"}</h1>
    {!data ? <p role="status">{error ? vi ? "Không thể tải quy tắc." : "Could not load rules." : vi ? "Đang tải…" : "Loading…"}</p> : <>
      <p>{enabled ? vi ? "Đang bật" : "Enabled" : vi ? "Đang tắt" : "Disabled"}</p>
      <p>{vi ? "Tích và dùng điểm cho sản phẩm, không áp dụng cho phí giao hàng hay dịch vụ xưởng. Thay đổi chỉ áp dụng cho báo giá mới." : "Earn and redeem points on merchandise, not shipping or workshop services. Changes apply only to new quotes."}</p>
      <form key={current?.revision} onSubmit={submit} className="staff-actions">
        <label>{earn}<Input name="earn" type="number" min="1" max="2147483647" defaultValue={current?.earn_vnd ?? ""} required /></label>
        <label>{redeem}<Input name="redeem" type="number" min="1" max="2147483647" defaultValue={current?.redeem_vnd ?? ""} required /></label>
        <label>{expires}<Input name="expires" type="number" min="1" max="3650" defaultValue={current?.expires_days ?? ""} required /></label>
        <Button type="submit" disabled={busy}>{vi ? "Lưu phiên bản mới" : "Publish new version"}</Button>
        {enabled && <Button type="button" variant="outline" disabled={busy} onClick={() => void publish({ earn_vnd: null, redeem_vnd: null, expires_days: null })}>{vi ? "Tắt điểm thưởng" : "Disable rewards"}</Button>}
      </form>
      {data.length > 0 && <><h2>{vi ? "Lịch sử phiên bản" : "Version history"}</h2><ul>
        {data.map((rule) => <li key={rule.revision}>{vi ? "Phiên bản" : "Version"} {rule.revision}: {rule.earn_vnd == null ? vi ? "Tắt" : "Disabled" : `${earn}: ${rule.earn_vnd}; ${redeem}: ${rule.redeem_vnd}; ${expires}: ${rule.expires_days}`}</li>)}
      </ul></>}
    </>}
    {message && <p role="status">{message}</p>}
  </section>;
}
