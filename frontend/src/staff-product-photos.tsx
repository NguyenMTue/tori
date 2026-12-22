import { useState, type FormEvent } from "react";
import { Link, useParams } from "react-router";
import type { Locale } from "./api";
import { Button } from "./components/ui/button";
import { Input } from "./components/ui/input";
import { request, RequestError, useAdminData } from "./staff-request";

type Photo = { id: string; url: string; alt_vi: string; alt_en: string; retired: boolean };

function ProductPhotos({ locale, slug }: { locale: Locale; slug: string }) {
  const vi = locale === "vi";
  const product = `/admin/products/${encodeURIComponent(slug)}`;
  const path = `${product}/photos`;
  const { data, setData, error } = useAdminData<Photo[]>(path);
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState("");
  const active = data?.filter((photo) => !photo.retired) ?? [];

  async function change(action: () => Promise<void>) {
    if (!data || busy) return;
    setBusy(true);
    setStatus("");
    try {
      await action();
      setStatus(vi ? "Đã lưu ảnh." : "Photo changes saved.");
    } catch (failure) {
      const code = failure instanceof RequestError ? failure.status : 0;
      setStatus(code === 409 ? (vi ? "Bộ ảnh đã thay đổi hoặc đã đầy. Hãy tải lại trang." : "The gallery changed or is full. Reload the page.")
        : [413, 415, 422].includes(code) ? (vi ? "Chọn ảnh JPEG hoặc PNG hợp lệ, tối đa 8 MiB và 4096 px mỗi chiều." : "Choose a valid JPEG or PNG, up to 8 MiB and 4096 px per side.")
        : (vi ? "Không thể lưu ảnh." : "Could not save the photo."));
    } finally {
      setBusy(false);
    }
  }

  function altFields(photo?: Photo) {
    return <>
      <label>{vi ? "Mô tả ảnh tiếng Việt" : "Vietnamese alt text"}<Input name="alt_vi" defaultValue={photo?.alt_vi} maxLength={300} required /></label>
      <label>{vi ? "Mô tả ảnh tiếng Anh" : "English alt text"}<Input name="alt_en" defaultValue={photo?.alt_en} maxLength={300} required /></label>
    </>;
  }

  function save(event: FormEvent<HTMLFormElement>, photo?: Photo) {
    event.preventDefault();
    const form = event.currentTarget;
    const fields = new FormData(form);
    const alt = { alt_vi: String(fields.get("alt_vi")).trim(), alt_en: String(fields.get("alt_en")).trim() };
    void change(async () => {
      if (photo) {
        const saved = await request<Photo>(`${path}/${photo.id}`, { method: "PATCH", body: JSON.stringify(alt) });
        setData(data!.map((row) => row.id === photo.id ? saved : row));
      } else {
        const file = fields.get("photo");
        if (!(file instanceof File)) return;
        if (file.size > 8 * 1024 * 1024) throw new RequestError(413);
        const response = await fetch(`/api${path}?${new URLSearchParams(alt)}`, { method: "POST", body: file, headers: { "Content-Type": "application/octet-stream" } });
        if (!response.ok) throw new RequestError(response.status);
        const saved = await response.json() as Photo;
        setData([...active, saved, ...data!.filter((row) => row.retired)]);
        form.reset();
      }
    });
  }

  function move(index: number, step: number) {
    const previous = active.map((photo) => photo.id);
    const ids = [...previous];
    [ids[index], ids[index + step]] = [ids[index + step], ids[index]];
    void change(async () => {
      const ordered = await request<Photo[]>(`${path}/order`, { method: "PUT", body: JSON.stringify({ previous, ids }) });
      setData([...ordered, ...data!.filter((row) => row.retired)]);
    });
  }

  function retire(photo: Photo) {
    void change(async () => {
      const saved = await request<Photo>(`${path}/${photo.id}/retire`, { method: "POST" });
      setData([...data!.filter((row) => row.id !== photo.id), saved]);
    });
  }

  return <>
    <Link className="back-link" to={product}>← {vi ? "Sản phẩm" : "Product"}</Link>
    <h1>{vi ? "Ảnh sản phẩm" : "Product photos"}</h1>
    <p className="wrap-anywhere">{slug}</p>
    <p>{vi ? "Ảnh đầu tiên hiển thị trên danh sách. Ngừng dùng ảnh không thay đổi đơn hàng đã đặt." : "The first photo appears in listings. Retiring a photo does not change placed orders."}</p>
    <form className="admin-panel" onSubmit={save}>
      <h2>{vi ? "Tải ảnh lên" : "Upload a photo"}</h2>
      <p>{vi ? "JPEG hoặc PNG, tối đa 8 MiB và 4096 px mỗi chiều." : "JPEG or PNG, up to 8 MiB and 4096 px per side."}</p>
      <fieldset disabled={busy || !data}>
        <label>{vi ? "Tệp ảnh" : "Image file"}<Input name="photo" type="file" accept="image/jpeg,image/png" required /></label>
        {altFields()}
        <Button type="submit">{vi ? "Tải ảnh lên" : "Upload photo"}</Button>
      </fieldset>
    </form>
    <p className="my-3" role="status">{status}</p>
    {error ? <p role="alert">{vi ? "Không tải được bộ ảnh." : "Could not load the gallery."}</p>
      : !data ? <p role="status">{vi ? "Đang tải…" : "Loading…"}</p>
      : !data.length ? <p>{vi ? "Chưa có ảnh tải lên." : "No uploaded photos yet."}</p>
      : <div className="grid gap-3 lg:grid-cols-2">{data.map((photo, index) => <form className="admin-panel" key={photo.id} aria-label={`${vi ? "Ảnh" : "Photo"} ${index + 1}`} onSubmit={(event) => save(event, photo)}>
        <h2>{vi ? "Ảnh" : "Photo"} {index + 1}{photo.retired && (vi ? " · Đã ngừng dùng" : " · Retired")}</h2>
        <img className="my-2 aspect-video w-full object-contain" src={photo.url} alt={photo[vi ? "alt_vi" : "alt_en"]} loading="lazy" />
        {!photo.retired && <fieldset disabled={busy}>
          {altFields(photo)}
          <div className="flex flex-wrap gap-2">
            <Button type="submit">{vi ? "Lưu mô tả" : "Save alt text"}</Button>
            <Button type="button" variant="outline" disabled={index === 0} onClick={() => move(index, -1)}>{vi ? "Đưa lên" : "Move up"}</Button>
            <Button type="button" variant="outline" disabled={index + 1 === active.length} onClick={() => move(index, 1)}>{vi ? "Đưa xuống" : "Move down"}</Button>
            <Button type="button" variant="outline" onClick={() => retire(photo)}>{vi ? "Ngừng dùng" : "Retire"}</Button>
          </div>
        </fieldset>}
      </form>)}</div>}
  </>;
}

export function StaffProductPhotos({ locale }: { locale: Locale }) {
  const { slug = "" } = useParams();
  return <ProductPhotos key={slug} locale={locale} slug={slug} />;
}
