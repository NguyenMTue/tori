import { useState } from "react";
import { Link } from "react-router";
import { Button } from "./components/ui/button";
import type { Locale } from "./api";
import { statusLabel } from "./staff-orders";
import { request, useAdminData } from "./staff-request";

type Store = { id: number; name_vi: string; name_en: string };
type Stock = { sku: string; lot: string; on_hand: number; held: number; revision: number };
type User = { id: string; email: string; role: string; store_id: number | null; active: boolean };
type Revenue = { currency: string; captured_sales_minor: number; settled_sale_refunds_minor: number; net_minor: number };
type Slot = { id: number; starts_at: string; ends_at: string; capacity: number; revision: number; closed: boolean; appointments: { order_id: string; state: string }[] };
type Workshop = { revision: number; intervals: number[][]; bookings: { id: string; order_id: string | null; name: string; starts_at: string; ends_at: string; state: string; revision: number }[] };

function useMutation(locale: Locale) {
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [version, setVersion] = useState(0);
  async function save(path: string, method: string, payload: object) {
    setBusy(true);
    setNotice("");
    try {
      await request(path, { method, body: JSON.stringify(payload) });
      setNotice(locale === "vi" ? "Đã lưu." : "Saved.");
    } catch {
      setNotice(locale === "vi" ? "Không xác nhận được thay đổi. Dữ liệu đang được tải lại." : "Could not confirm the change. Refreshing data.");
    } finally {
      setVersion((value) => value + 1);
      setBusy(false);
    }
  }
  return { busy, notice, version, save };
}

function LoadStatus({ locale, error }: { locale: Locale; error?: boolean }) {
  return error ? <p role="alert">{locale === "vi" ? "Không thể tải dữ liệu." : "Could not load data."}</p>
    : <p role="status">{locale === "vi" ? "Đang tải…" : "Loading…"}</p>;
}

function StoreSelect({ stores, value, setValue, locale }: { stores: Store[]; value: number; setValue: (value: number) => void; locale: Locale }) {
  return <label>{locale === "vi" ? "Cửa hàng" : "Store"}<select value={value} onChange={(event) => setValue(Number(event.target.value))}>
    {stores.map((row) => <option key={row.id} value={row.id}>{locale === "vi" ? row.name_vi : row.name_en}</option>)}
  </select></label>;
}

export function StaffStock({ locale }: { locale: Locale }) {
  const vi = locale === "vi";
  const stores = useAdminData<Store[]>("/admin/desk-stores");
  const [selected, setSelected] = useState(0);
  const store = selected || stores.data?.[0]?.id;
  const [sku, setSku] = useState("");
  const [offset, setOffset] = useState(0);
  const mutation = useMutation(locale);
  const path = `/admin/stock/${store}`;
  const { data, error } = useAdminData<Stock[]>(store ? `${path}?${new URLSearchParams({ sku, offset: String(offset), v: String(mutation.version) })}` : null);

  function form(row?: Stock) {
    return <form className="staff-actions" onSubmit={(event) => {
      event.preventDefault();
      const fields = new FormData(event.currentTarget);
      void mutation.save(path, "POST", { ...Object.fromEntries(fields), sku: row?.sku ?? fields.get("sku"), lot: row?.lot ?? fields.get("lot"), action: fields.get("action") ?? "receive", delta: Number(fields.get("delta")), revision: row?.revision ?? 0 });
    }}>
      {row ? <label>{vi ? "Thao tác" : "Action"}<select name="action"><option value="receive">{vi ? "Nhập hàng" : "Receive"}</option><option value="adjust">{vi ? "Điều chỉnh" : "Adjust"}</option></select></label> : <>
        <label>SKU<input name="sku" required maxLength={200} /></label><label>{vi ? "Lô hàng" : "Lot"}<input name="lot" required maxLength={100} /></label>
      </>}
      <label>{vi ? "Thay đổi số lượng" : "Quantity change"}<input type="number" name="delta" required min={row ? -2147483647 : 1} max={2147483647} /></label>
      <label>{vi ? "Lý do" : "Reason"}<input name="reason" required maxLength={1000} /></label>
      <Button type="submit" disabled={mutation.busy}>{vi ? "Ghi nhận" : "Record"}</Button>
    </form>;
  }

  return <><h1>{vi ? "Kho hàng" : "Inventory"}</h1><p role="status">{mutation.notice}</p>
    {!store || !stores.data ? <LoadStatus locale={locale} error={stores.error} /> : <div className="staff-panels">
      <div className="staff-actions"><StoreSelect stores={stores.data} value={store} setValue={(id) => { setSelected(id); setOffset(0); }} locale={locale} />
        <form className="staff-actions" onSubmit={(event) => { event.preventDefault(); setSku(String(new FormData(event.currentTarget).get("sku")).trim()); setOffset(0); }}>
          <label>{vi ? "Lọc theo SKU" : "Filter by SKU"}<input name="sku" maxLength={200} /></label><Button type="submit">{vi ? "Lọc" : "Filter"}</Button>
        </form>
      </div>
      <section className="admin-panel" key={`${store}:${mutation.version}`}><h2>{vi ? "Nhập lô mới" : "Receive a new lot"}</h2>{form()}</section>
      {!data ? <LoadStatus locale={locale} error={error} /> : !data.length ? <p>{vi ? "Không tìm thấy lô hàng." : "No lots found."}</p> : data.map((row) => <section className="admin-panel" key={`${store}:${row.sku}:${row.lot}:${row.revision}`}>
        <h2>{row.sku} · {row.lot}</h2><p>{vi ? "Trong kho" : "On hand"}: {row.on_hand} · {vi ? "Đang giữ" : "Held"}: {row.held}</p>{form(row)}
      </section>)}
      <PageButtons locale={locale} offset={offset} go={setOffset} size={50} more={data?.length === 50} />
    </div>}
  </>;
}

function PageButtons({ locale, offset, go, size, more }: { locale: Locale; offset: number; go: (offset: number) => void; size: number; more: boolean }) {
  return <div className="staff-actions"><Button disabled={!offset} onClick={() => go(offset - size)}>{locale === "vi" ? "Trang trước" : "Previous page"}</Button><Button disabled={!more} onClick={() => go(offset + size)}>{locale === "vi" ? "Trang sau" : "Next page"}</Button></div>;
}

const roles = { customer: ["Khách hàng", "Customer"], staff: ["Nhân viên", "Staff"], admin: ["Quản trị viên", "Admin"] };

function UserRole({ row, stores, email, locale, mutation }: { row: User; stores: Store[]; email: string; locale: Locale; mutation: ReturnType<typeof useMutation> }) {
  const vi = locale === "vi";
  const [role, setRole] = useState(row.role);
  return <section className="admin-panel"><h2>{row.email}</h2><p>{roles[row.role as keyof typeof roles]?.[vi ? 0 : 1]} · {row.active ? (vi ? "Đang hoạt động" : "Active") : (vi ? "Ngừng hoạt động" : "Inactive")}</p>
    {row.email !== email && <form className="staff-actions" onSubmit={(event) => {
      event.preventDefault();
      const form = new FormData(event.currentTarget);
      void mutation.save(`/admin/users/${row.id}/role`, "PUT", { role, store_id: role === "staff" ? Number(form.get("store")) : null, previous_role: row.role, previous_store_id: row.store_id, reason: form.get("reason") });
    }}>
      <label>{vi ? "Vai trò" : "Role"}<select value={role} onChange={(event) => setRole(event.target.value)}>{Object.entries(roles).map(([key, label]) => <option value={key} key={key}>{label[vi ? 0 : 1]}</option>)}</select></label>
      {role === "staff" && <label>{vi ? "Cửa hàng" : "Store"}<select name="store" required defaultValue={row.store_id ?? ""}><option value="" disabled>—</option>{stores.map((store) => <option key={store.id} value={store.id}>{vi ? store.name_vi : store.name_en}</option>)}</select></label>}
      <label>{vi ? "Lý do" : "Reason"}<input name="reason" required maxLength={1000} /></label><Button type="submit" disabled={mutation.busy}>{vi ? "Lưu vai trò" : "Save role"}</Button>
    </form>}
  </section>;
}

export function StaffUsers({ locale, email }: { locale: Locale; email: string }) {
  const vi = locale === "vi";
  const [offset, setOffset] = useState(0);
  const mutation = useMutation(locale);
  const stores = useAdminData<Store[]>("/admin/desk-stores");
  const users = useAdminData<User[]>(`/admin/users?offset=${offset}&v=${mutation.version}`);
  return <><h1>{vi ? "Người dùng và vai trò" : "Users and roles"}</h1><p role="status">{mutation.notice}</p>
    {!stores.data || !users.data ? <LoadStatus locale={locale} error={stores.error || users.error} /> : <div className="staff-panels">
      {users.data.map((row) => <UserRole key={`${row.id}:${mutation.version}`} row={row} stores={stores.data!} locale={locale} email={email} mutation={mutation} />)}
      <PageButtons locale={locale} offset={offset} go={setOffset} size={25} more={users.data.length === 25} />
    </div>}
  </>;
}

export function StaffRevenue({ locale }: { locale: Locale }) {
  const vi = locale === "vi";
  const { data, error } = useAdminData<Revenue[]>("/admin/revenue");
  return <><h1>{vi ? "Doanh thu" : "Revenue"}</h1><p>{vi ? "Tổng giao dịch bán hàng đã thu, trừ các khoản hoàn tiền đã hoàn tất, theo đơn vị tiền tệ." : "Captured sales less settled refunds, by currency, for all time."}</p>
    {!data ? <LoadStatus locale={locale} error={error} /> : !data.length ? <p>{vi ? "Chưa có khoản thu." : "No captured sales."}</p> : <div className="staff-panels">{data.map((row) => {
      const money = (amount: number) => new Intl.NumberFormat(locale, { style: "currency", currency: row.currency }).format(amount / (row.currency === "VND" ? 1 : 100));
      return <section className="admin-panel" key={row.currency}><h2>{row.currency}</h2><dl>
        <dt>{vi ? "Đã thu" : "Captured"}</dt><dd>{money(row.captured_sales_minor)}</dd>
        <dt>{vi ? "Đã hoàn tiền" : "Refunded"}</dt><dd>{money(row.settled_sale_refunds_minor)}</dd>
        <dt>{vi ? "Doanh thu ròng" : "Net"}</dt><dd>{money(row.net_minor)}</dd>
      </dl></section>;
    })}</div>}
  </>;
}

const localDay = (instant: Date) => new Intl.DateTimeFormat("en-CA", { dateStyle: "short", timeZone: "Asia/Ho_Chi_Minh" }).format(instant);
const timeLabel = (instant: string, locale: Locale) => new Intl.DateTimeFormat(locale, { timeStyle: "short", timeZone: "Asia/Ho_Chi_Minh" }).format(new Date(instant));
const minuteLabel = (minute: number) => `${String(Math.floor(minute / 60)).padStart(2, "0")}:${String(minute % 60).padStart(2, "0")}`;

export function StaffCalendar({ locale, role, mode }: { locale: Locale; role: string; mode: "pickup" | "workshop" }) {
  const vi = locale === "vi";
  const stores = useAdminData<Store[]>("/admin/desk-stores");
  const [selected, setSelected] = useState(0);
  const [day, setDay] = useState(() => localDay(new Date()));
  const store = selected || stores.data?.[0]?.id;
  const mutation = useMutation(locale);
  const path = store && day ? `/admin/${mode}-calendar/${store}/${day}?v=${mutation.version}` : null;
  const pickup = useAdminData<Slot[]>(mode === "pickup" ? path : null);
  const workshop = useAdminData<Workshop>(mode === "workshop" ? path : null);

  function slotEditor(row?: Slot) {
    return <form className="staff-actions" onSubmit={(event) => {
      event.preventDefault();
      const form = new FormData(event.currentTarget);
      void mutation.save(`/admin/pickup-slots${row ? `/${row.id}` : ""}`, row ? "PUT" : "POST", { store_id: store, starts_at: row?.starts_at ?? `${day}T${form.get("start")}:00+07:00`, ends_at: row?.ends_at ?? `${day}T${form.get("end")}:00+07:00`, capacity: Number(form.get("capacity")), closed: form.has("closed"), revision: row?.revision });
    }}>
      {!row && <><label>{vi ? "Bắt đầu" : "Starts"}<input name="start" type="time" required /></label><label>{vi ? "Kết thúc" : "Ends"}<input name="end" type="time" required /></label></>}
      <label>{vi ? "Sức chứa" : "Capacity"}<input name="capacity" type="number" defaultValue={row?.capacity ?? 1} min={0} max={2147483647} required /></label>
      {row && <label>{vi ? "Đóng khung giờ" : "Close slot"}<input name="closed" type="checkbox" defaultChecked={row.closed} /></label>}
      <Button type="submit" disabled={mutation.busy}>{row ? (vi ? "Lưu" : "Save") : (vi ? "Thêm khung giờ" : "Add slot")}</Button>
    </form>;
  }

  return <><h1>{mode === "pickup" ? (vi ? "Lịch nhận hàng" : "Pickup calendar") : (vi ? "Lịch xưởng" : "Workshop calendar")}</h1><p role="status">{mutation.notice}</p>
    {store && stores.data ? <div className="staff-panels">
      <div className="staff-actions"><StoreSelect stores={stores.data} locale={locale} value={store} setValue={setSelected} /><label>{vi ? "Ngày (giờ Việt Nam)" : "Date (Vietnam time)"}<input value={day} type="date" onChange={(event) => setDay(event.target.value)} /></label></div>
      {day && (mode === "pickup" ? !pickup.data ? <LoadStatus locale={locale} error={pickup.error} /> : <>
        {role === "admin" && <section className="admin-panel" key={path}><h2>{vi ? "Khung giờ mới" : "New pickup slot"}</h2>{slotEditor()}</section>}
        {!pickup.data.length && <p>{vi ? "Không có khung giờ." : "No pickup slots."}</p>}
        {pickup.data.map((row) => <section className="admin-panel" key={`${path}:${row.id}`}><h2>{timeLabel(row.starts_at, locale)}–{timeLabel(row.ends_at, locale)}</h2>
          <p>{vi ? "Sức chứa" : "Capacity"}: {row.capacity}{row.closed && (vi ? " · Đã đóng" : " · Closed")}</p>
          <ul className="staff-list">{row.appointments.map((item) => <li key={item.order_id}><Link to={`/admin/orders/${item.order_id}`}>{item.order_id}</Link> · {statusLabel(item.state, locale)}</li>)}</ul>
          {role === "admin" && slotEditor(row)}
        </section>)}
      </> : !workshop.data ? <LoadStatus locale={locale} error={workshop.error} /> : <>
        {role === "admin" && <section className="admin-panel" key={path}><h2>{vi ? "Giờ làm việc" : "Workshop hours"}</h2><form className="staff-actions" onSubmit={(event) => {
          event.preventDefault();
          const raw = String(new FormData(event.currentTarget).get("intervals")).trim();
          const intervals = raw ? raw.split(",").map((pair) => pair.trim().split("-").map((time) => { const [hour, minute] = time.split(":").map(Number); return hour * 60 + minute; })) : [];
          void mutation.save(`/admin/workshop/days/${store}/${day}`, "PUT", { revision: workshop.data?.revision, intervals });
        }}><label>{vi ? "Các khung giờ, phân cách bằng dấu phẩy" : "Comma-separated time ranges"}<input name="intervals" defaultValue={workshop.data.intervals.map((pair) => pair.map(minuteLabel).join("-")).join(",")} pattern="(?:[0-9]{2}:[0-9]{2}-[0-9]{2}:[0-9]{2})(?:, *[0-9]{2}:[0-9]{2}-[0-9]{2}:[0-9]{2})*" placeholder="09:00-12:00, 13:00-18:00" /></label><Button type="submit" disabled={mutation.busy}>{vi ? "Lưu" : "Save"}</Button></form></section>}
        {!workshop.data.bookings.length && <p>{vi ? "Không có lịch hẹn." : "No workshop bookings."}</p>}
        {workshop.data.bookings.map((row) => <section className="admin-panel" key={row.id}><h2>{row.name}</h2><p>{timeLabel(row.starts_at, locale)}–{timeLabel(row.ends_at, locale)} · {statusLabel(row.state, locale)}</p>{row.order_id && <Link to={`/admin/orders/${row.order_id}`}>{vi ? "Xem đơn hàng" : "View order"}</Link>}</section>)}
      </>)}
    </div> : <LoadStatus locale={locale} error={stores.error} />}
  </>;
}
