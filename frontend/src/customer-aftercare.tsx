import { useRef, useState } from "react";
import { ShopApiError, shopRequest } from "./api";
import type { Locale } from "./api";
import { AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent, AlertDialogDescription, AlertDialogFooter, AlertDialogHeader, AlertDialogTitle, AlertDialogTrigger } from "./components/ui/alert-dialog";
import { Button } from "./components/ui/button";
import { Input } from "./components/ui/input";
import { NativeSelect, NativeSelectOption } from "./components/ui/native-select";
import { Textarea } from "./components/ui/textarea";

export type Aftercare = {
  cancel_pickup: boolean;
  cancel_shipment_ids: string[];
  return_units: { unit_id: string; cutoff_at: string; change_of_mind: boolean }[];
  return_claims: { id: string; unit_id: string; status: string; requested_at: string; photos?: string[] }[];
};

type AftercareOrder = {
  revision: number;
  aftercare: Aftercare;
  lines: { id: string; name: string; size: string | null; finish: string | null }[];
  units: { id: string; line_id: string; shipment_id: string | null; net_minor: number; disposition: string }[];
  shipments: { id: string; promised_on: string }[];
};

type Attempt = { endpoint: string; key: string; body?: object; done: "cancelled" | "requested" | "withdrawn" };

const copy = {
  en: {
    cancel: "Cancel goods", pickup: "Cancel all goods for pickup", shipments: "Cancel selected shipments", shipment: "Shipment",
    cancelTerms: "Cancellation applies only to the selected goods, not workshop visits.", confirm: "I want to cancel these goods",
    returns: "Request a return", issue: "Return type", choose: "Choose a return type", reason: "Reason for return", send: "Send return request", unit: "Unit",
    terms: "Returns are reviewed before any refund. Delivery fees are not refunded for returns.", cutoff: "Change-of-mind cutoff (exclusive)",
    claims: "Return requests", cancelled: "Cancellation recorded. Check Refunds for any amount due.", requested: "Return request received. Submitting a request does not issue a refund.",
    stale: "The order or its eligibility changed. Review the updated order and select again.", refreshError: "Could not refresh the order. Update its status before trying again.",
    uncertain: "The result could not be confirmed. Retry the same submission to check it without creating a duplicate.", retry: "Retry same submission",
    withdraw: "Withdraw request", withdrawTitle: "Withdraw this request?", withdrawTerms: "The item stays with you and the return deadline does not change. After the deadline you can no longer return it for a change of mind.", keep: "Keep request", withdrawn: "Request withdrawn.",
    photos: "Photos of the fault (optional)", photoTerms: "Up to 3 JPEG or PNG photos of one item, 8 MiB and 4096 px per side at most. Only you and the shop can see them.", photoChoice: "Choose at most 3 photos and only one item.", photo: "Photo",
    photoInvalid: "A photo could not be read. Use a JPEG or PNG up to 8 MiB and 4096 px per side. Nothing was sent.", photoLimit: "You have uploaded too many photos today. Send the request without photos or try again tomorrow.", photoFailed: "The photos could not be uploaded. Nothing was sent, please try again.",
    issues: { change_of_mind: "Change of mind", faulty: "Faulty goods", wrong: "Wrong goods", wrong_fit: "Wrong fit" },
    statuses: { requested: "Awaiting review", approved: "Approved", received: "Received for inspection", rejected: "Rejected", completed: "Return completed", withdrawn: "Withdrawn" },
  },
  vi: {
    cancel: "Hủy hàng", pickup: "Hủy toàn bộ hàng nhận tại cửa hàng", shipments: "Hủy các kiện hàng đã chọn", shipment: "Kiện hàng",
    cancelTerms: "Chỉ hủy hàng đã chọn, không hủy lịch hẹn xưởng.", confirm: "Tôi muốn hủy các món hàng này",
    returns: "Yêu cầu trả hàng", issue: "Loại yêu cầu trả hàng", choose: "Chọn loại yêu cầu", reason: "Lý do trả hàng", send: "Gửi yêu cầu trả hàng", unit: "Món",
    terms: "Yêu cầu được xem xét trước khi hoàn tiền. Phí giao hàng không được hoàn khi trả hàng.", cutoff: "Hạn đổi ý (không bao gồm thời điểm này)",
    claims: "Yêu cầu trả hàng đã gửi", cancelled: "Đã ghi nhận hủy hàng. Xem mục Hoàn tiền để biết số tiền chờ hoàn.", requested: "Đã nhận yêu cầu trả hàng. Việc gửi yêu cầu không đồng nghĩa với hoàn tiền.",
    stale: "Đơn hàng hoặc điều kiện đã thay đổi. Hãy kiểm tra đơn đã cập nhật và chọn lại.", refreshError: "Không thể tải lại đơn hàng. Hãy cập nhật trạng thái trước khi thử lại.",
    uncertain: "Chưa thể xác nhận kết quả. Hãy gửi lại cùng yêu cầu để kiểm tra mà không tạo yêu cầu trùng lặp.", retry: "Gửi lại cùng yêu cầu",
    withdraw: "Rút yêu cầu", withdrawTitle: "Rút yêu cầu này?", withdrawTerms: "Bạn giữ lại món hàng, hạn trả hàng không thay đổi. Quá hạn đó, bạn không thể trả hàng vì đổi ý nữa.", keep: "Giữ yêu cầu", withdrawn: "Đã rút yêu cầu.",
    photos: "Ảnh chỗ lỗi (không bắt buộc)", photoTerms: "Tối đa 3 ảnh JPEG hoặc PNG của một món, mỗi ảnh tối đa 8 MiB và 4096 px mỗi chiều. Chỉ bạn và cửa hàng xem được.", photoChoice: "Chọn tối đa 3 ảnh và chỉ một món.", photo: "Ảnh",
    photoInvalid: "Có ảnh không đọc được. Hãy dùng ảnh JPEG hoặc PNG, tối đa 8 MiB và 4096 px mỗi chiều. Yêu cầu chưa được gửi.", photoLimit: "Hôm nay bạn đã tải lên quá nhiều ảnh. Hãy gửi yêu cầu không kèm ảnh hoặc thử lại vào ngày mai.", photoFailed: "Chưa tải được ảnh lên. Yêu cầu chưa được gửi, hãy thử lại.",
    issues: { change_of_mind: "Đổi ý", faulty: "Hàng lỗi", wrong: "Giao sai hàng", wrong_fit: "Không tương thích" },
    statuses: { requested: "Chờ xem xét", approved: "Đã duyệt", received: "Đã nhận để kiểm tra", rejected: "Đã từ chối", completed: "Đã hoàn tất trả hàng", withdrawn: "Đã rút" },
  },
};

async function uploadPhoto(path: string, file: File) {
  const response = await fetch(`/api${path}/return-photos`, { method: "POST", credentials: "same-origin", body: file, headers: { "Content-Type": "application/octet-stream" } });
  if (!response.ok) throw new ShopApiError(response.status);
  return (await response.json() as { id: string }).id;
}

export function CustomerAftercare({ locale, path, order, money, time, refreshVersion, reload }: {
  locale: Locale; path: string; order: AftercareOrder; money: (amount: number) => string;
  time: (timestamp: string) => string; refreshVersion: number; reload: () => Promise<void>;
}) {
  const text = copy[locale];
  const { aftercare } = order;
  const [shipmentIds, setShipmentIds] = useState<string[]>([]);
  const [unitIds, setUnitIds] = useState<string[]>([]);
  const [confirmed, setConfirmed] = useState(false);
  const [issue, setIssue] = useState("");
  const [reason, setReason] = useState("");
  const [photos, setPhotos] = useState<File[]>([]);
  const photoInput = useRef<HTMLInputElement>(null);
  const uploads = useRef(new Map<File, string>());
  const [withdrawing, setWithdrawing] = useState<string>();
  const [attempt, setAttempt] = useState<Attempt>();
  const [busy, setBusy] = useState(false);
  const sending = useRef(false);
  const [notice, setNotice] = useState<Attempt["done"] | "stale" | "refreshError" | "uncertain" | "photoInvalid" | "photoLimit" | "photoFailed">();
  const [failedRefresh, setFailedRefresh] = useState<number>();
  const [selectionRevision, setSelectionRevision] = useState(order.revision);
  const eligibleShipments = order.shipments.filter((shipment) => aftercare.cancel_shipment_ids.includes(shipment.id));
  const eligibleUnits = aftercare.return_units.filter((unit) => issue !== "change_of_mind" || unit.change_of_mind);
  const currentSelection = selectionRevision === order.revision;
  const selectedShipments = currentSelection ? eligibleShipments.map(({ id }) => id).filter((id) => shipmentIds.includes(id)) : [];
  const selectedUnits = currentSelection ? eligibleUnits.map(({ unit_id }) => unit_id).filter((id) => unitIds.includes(id)) : [];
  const chosenPhotos = issue === "faulty" ? photos : [];
  const photoProblem = chosenPhotos.length > 3 || chosenPhotos.length > 0 && selectedUnits.length > 1;
  const disabled = busy || !!attempt || failedRefresh === refreshVersion;

  function startSelection() {
    if (currentSelection) return;
    setSelectionRevision(order.revision);
    setShipmentIds([]);
    setUnitIds([]);
    setConfirmed(false);
  }

  function unitLabel(id: string) {
    const unit = order.units.find((item) => item.id === id);
    const line = unit && order.lines.find((item) => item.id === unit.line_id);
    if (!unit || !line) return id;
    const ordinal = order.units.filter((item) => item.line_id === unit.line_id).indexOf(unit) + 1;
    return [line.name, line.size, line.finish, `${text.unit} ${ordinal}`, money(unit.net_minor)].filter(Boolean).join(" · ");
  }

  async function submit(next: Attempt) {
    if (sending.current) return;
    sending.current = true;
    setBusy(true);
    setNotice(undefined);
    try {
      await shopRequest(`${path}/${next.endpoint}`, "POST", next.body, { "Idempotency-Key": next.key });
    } catch (error) {
      if (!(error instanceof ShopApiError) || error.status >= 500) {
        setAttempt(next);
        setNotice("uncertain");
        sending.current = false;
        setBusy(false);
        return;
      }
      setNotice("stale");
    }
    try {
      await reload();
      setNotice((current) => current === "stale" ? current : next.done);
    } catch {
      setNotice("refreshError");
      setFailedRefresh(refreshVersion);
    } finally {
      setAttempt(undefined);
      setShipmentIds([]);
      setUnitIds([]);
      setPhotos([]);
      if (photoInput.current) photoInput.current.value = "";
      setConfirmed(false);
      sending.current = false;
      setBusy(false);
    }
  }

  async function sendReturn() {
    if (sending.current) return;
    const body = { revision: order.revision, unit_ids: selectedUnits, issue, reason: reason.trim() };
    if (chosenPhotos.length) {
      sending.current = true;
      setBusy(true);
      setNotice(undefined);
      try {
        // A photo that arrived is kept for the next try.
        for (const file of chosenPhotos) {
          if (!uploads.current.has(file)) uploads.current.set(file, await uploadPhoto(path, file));
        }
      } catch (error) {
        const status = error instanceof ShopApiError ? error.status : 0;
        setNotice([413, 415, 422].includes(status) ? "photoInvalid" : status === 429 ? "photoLimit" : "photoFailed");
        setBusy(false);
        return;
      } finally {
        sending.current = false;
      }
    }
    await submit({
      endpoint: "returns", done: "requested", key: crypto.randomUUID(),
      body: chosenPhotos.length ? { ...body, photo_ids: chosenPhotos.map((file) => uploads.current.get(file)) } : body,
    });
  }

  return <>
    {(aftercare.cancel_pickup || eligibleShipments.length > 0) && <>
      <h2>{text.cancel}</h2>
      <p>{text.cancelTerms}</p>
      <form className="checkout-fields" onSubmit={(event) => {
        event.preventDefault();
        if (!disabled && currentSelection && confirmed && (aftercare.cancel_pickup || selectedShipments.length)) void submit({
          endpoint: "cancel", done: "cancelled", key: crypto.randomUUID(), body: { revision: order.revision, shipment_ids: selectedShipments },
        });
      }}>
        <fieldset className="checkout-fields" disabled={disabled}>
          {eligibleShipments.map((shipment) => <label key={shipment.id}>
            <input type="checkbox" checked={selectedShipments.includes(shipment.id)} onChange={(event) => {
              startSelection();
              setShipmentIds(event.target.checked ? [...selectedShipments, shipment.id] : selectedShipments.filter((id) => id !== shipment.id));
              setConfirmed(false);
            }} /> {text.shipment} {order.shipments.indexOf(shipment) + 1} · {shipment.promised_on} · {order.units.filter((unit) => unit.shipment_id === shipment.id).map((unit) => unitLabel(unit.id)).join(", ")}
          </label>)}
          <label><input type="checkbox" checked={currentSelection && confirmed} onChange={(event) => { startSelection(); setConfirmed(event.target.checked); }} required /> {text.confirm}</label>
        </fieldset>
        <Button type="submit" disabled={disabled || !currentSelection || !confirmed || (!aftercare.cancel_pickup && !selectedShipments.length)}>{aftercare.cancel_pickup ? text.pickup : text.shipments}</Button>
      </form>
    </>}
    {aftercare.return_units.length > 0 && <>
      <h2>{text.returns}</h2>
      <p>{text.terms}</p>
      <form className="checkout-fields" onSubmit={(event) => {
        event.preventDefault();
        if (!disabled && issue && selectedUnits.length && selectedUnits.length <= 100 && reason.trim() && !photoProblem) void sendReturn();
      }}>
        <fieldset className="checkout-fields" disabled={disabled}>
          <label>{text.issue}<NativeSelect value={issue} onChange={(event) => { setIssue(event.target.value); setUnitIds([]); setPhotos([]); }} required>
            <NativeSelectOption value="">{text.choose}</NativeSelectOption>
            {Object.entries(text.issues).map(([value, label]) => <NativeSelectOption key={value} value={value} disabled={value === "change_of_mind" && !aftercare.return_units.some((unit) => unit.change_of_mind)}>{label}</NativeSelectOption>)}
          </NativeSelect></label>
          {issue && eligibleUnits.map((unit) => <label key={unit.unit_id}>
            <input type="checkbox" checked={selectedUnits.includes(unit.unit_id)} onChange={(event) => {
              startSelection();
              setUnitIds(event.target.checked ? [...selectedUnits, unit.unit_id] : selectedUnits.filter((id) => id !== unit.unit_id));
            }} /> {unitLabel(unit.unit_id)}{issue === "change_of_mind" && ` · ${text.cutoff}: ${time(unit.cutoff_at)}`}
          </label>)}
          <label>{text.reason}<Textarea value={reason} onChange={(event) => setReason(event.target.value)} maxLength={1000} required /></label>
          {issue === "faulty" && <>
            <label>{text.photos}<Input ref={photoInput} type="file" accept="image/jpeg,image/png" multiple aria-describedby="return-photo-terms" onChange={(event) => setPhotos([...event.target.files ?? []])} /></label>
            <p id="return-photo-terms">{text.photoTerms}</p>
            {photoProblem && <p role="alert">{text.photoChoice}</p>}
          </>}
        </fieldset>
        <Button type="submit" disabled={disabled || !issue || !selectedUnits.length || selectedUnits.length > 100 || !reason.trim() || photoProblem}>{text.send}</Button>
      </form>
    </>}
    {notice && <p role={notice === "cancelled" || notice === "requested" || notice === "withdrawn" ? "status" : "alert"}>{text[notice]}</p>}
    {attempt && <Button type="button" disabled={busy} onClick={() => void submit(attempt)}>{text.retry}</Button>}
    {aftercare.return_claims.length > 0 && <><h2>{text.claims}</h2><ul>{aftercare.return_claims.map((claim) => <li key={claim.id}>
      {unitLabel(claim.unit_id)} · {text.statuses[claim.status as keyof typeof text.statuses] ?? claim.status} · {time(claim.requested_at)}
      {["requested", "approved"].includes(claim.status) && <AlertDialog open={withdrawing === claim.id} onOpenChange={(open) => setWithdrawing(open ? claim.id : undefined)}>
        <AlertDialogTrigger render={<Button type="button" variant="outline" className="ms-2" disabled={disabled} />}>{text.withdraw}</AlertDialogTrigger>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>{text.withdrawTitle}</AlertDialogTitle>
            <AlertDialogDescription>{unitLabel(claim.unit_id)}. {text.withdrawTerms}</AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>{text.keep}</AlertDialogCancel>
            <AlertDialogAction type="button" onClick={() => {
              setWithdrawing(undefined);
              void submit({ endpoint: `returns/${claim.id}/withdraw`, done: "withdrawn", key: crypto.randomUUID() });
            }}>{text.withdraw}</AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>}
      {!!claim.photos?.length && <span className="mt-2 flex flex-wrap gap-2">{claim.photos.map((id, index) => <a key={id} href={`/api${path}/return-photos/${id}`} target="_blank" rel="noreferrer">
        <img className="h-20 w-20 object-cover" src={`/api${path}/return-photos/${id}`} alt={`${text.photo} ${index + 1}`} loading="lazy" />
      </a>)}</span>}
    </li>)}</ul></>}
  </>;
}
