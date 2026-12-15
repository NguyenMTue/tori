import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { Link, Navigate, Route, Routes, useParams } from "react-router";
import { BirdControls } from "./bird-controls";
import { BrandLink } from "./bird-mark";
import { SiteFooter } from "./site-footer";
import type { Locale } from "./api";

type Profile = { email: string; role: string };
type Card = { slug: string; name: string; category: string; published: boolean };
type Translation = { name: string; description: string };
type Product = Omit<Card, "name"> & {
  revision: number;
  translations: Partial<Record<Locale, Translation>>;
  stock: { sku: string; store: string; available: number }[];
};

class RequestError extends Error {
  constructor(readonly status: number) {
    super(`HTTP ${status}`);
  }
}

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`/api${path}`, {
    ...options,
    headers: { Accept: "application/json", ...(options?.body ? { "Content-Type": "application/json" } : {}) },
  });
  if (!response.ok) throw new RequestError(response.status);
  return response.status === 204 ? undefined as T : response.json() as Promise<T>;
}

function useAdminData<T>(path: string) {
  const [data, setData] = useState<T>();
  const [error, setError] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    setData(undefined);
    setError(false);
    void request<T>(path, { signal: controller.signal }).then(setData, () => {
      if (!controller.signal.aborted) setError(true);
    });
    return () => controller.abort();
  }, [path]);
  return { data, setData, error };
}

function ProductList({ locale }: { locale: Locale }) {
  const vi = locale === "vi";
  const { data, error } = useAdminData<Card[]>(`/admin/products?locale=${locale}`);
  return <>
    <h1>{vi ? "Sản phẩm" : "Products"}</h1>
    {error ? <p role="status">{vi ? "Không tải được sản phẩm." : "Could not load products."}</p>
      : data ? <ul className="admin-product-list">{data.map((product) => <li key={product.slug}>
        <Link to={`/admin/products/${encodeURIComponent(product.slug)}`}>
          <strong>{product.name}</strong>
          <span>{product.published ? (vi ? "Đã đăng" : "Published") : (vi ? "Bản nháp" : "Draft")}</span>
          <span aria-hidden="true">↗</span>
        </Link>
      </li>)}</ul>
      : <p role="status">{vi ? "Đang tải…" : "Loading…"}</p>}
  </>;
}

const emptyTranslation = { name: "", description: "" };

function ProductEditor({ locale, role }: { locale: Locale; role: string }) {
  const { slug = "" } = useParams();
  const vi = locale === "vi";
  const path = `/admin/products/${encodeURIComponent(slug)}?locale=${locale}`;
  const { data, setData, error } = useAdminData<Product>(path);
  const [saveStatus, setSaveStatus] = useState<"idle" | "saving" | "saved" | "conflict" | "error">("idle");
  const readonly = role !== "admin";
  const messages = {
    idle: "",
    saving: vi ? "Đang lưu…" : "Saving…",
    saved: vi ? "Đã lưu." : "Saved.",
    conflict: vi ? "Sản phẩm đã thay đổi. Tải lại trang trước khi lưu." : "The product changed. Reload before saving.",
    error: vi ? "Không lưu được thay đổi." : "Could not save changes.",
  };

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!data) return;
    setSaveStatus("saving");
    const form = new FormData(event.currentTarget);
    function translation(language: Locale) {
      return { name: form.get(`${language}-name`), description: form.get(`${language}-description`) };
    }
    try {
      const updated = await request<Product>(path, {
        method: "PATCH",
        body: JSON.stringify({ revision: data.revision, vi: translation("vi"), en: translation("en") }),
      });
      setData(updated);
      setSaveStatus("saved");
    } catch (e) {
      setSaveStatus(e instanceof RequestError && e.status === 409 ? "conflict" : "error");
    }
  }

  return <>
    <Link className="back-link" to="/admin/products">← {vi ? "Sản phẩm" : "Products"}</Link>
    {error ? <p role="status">{vi ? "Không tải được sản phẩm." : "Could not load product."}</p>
      : data ? <>
        <h1>{data.translations[locale]?.name ?? data.slug}</h1>
        <div className="admin-editor">
          <form className="admin-panel" key={`${slug}:${data.revision}`} onSubmit={(event) => void save(event)}>
            <h2>{vi ? "Nội dung" : "Product details"}</h2>
            {(["vi", "en"] as const).map((language) => {
              const value = data.translations[language] ?? emptyTranslation;
              return <fieldset key={language} disabled={saveStatus === "saving"}>
                <legend>{language === "vi" ? "Tiếng Việt" : "English"}</legend>
                <label>{vi ? "Tên" : "Name"}<input name={`${language}-name`} defaultValue={value.name} required maxLength={180} readOnly={readonly} /></label>
                <label>{vi ? "Mô tả" : "Description"}<textarea name={`${language}-description`} defaultValue={value.description} maxLength={5000} readOnly={readonly} /></label>
              </fieldset>;
            })}
            {!readonly && <button className="inverse" disabled={saveStatus === "saving" || saveStatus === "conflict"}>{vi ? "Lưu thay đổi" : "Save changes"}</button>}
            {saveStatus !== "idle" && <p className="admin-status" role="status">{messages[saveStatus]}</p>}
          </form>
          <section className="admin-panel admin-stock">
            <h2>{vi ? "Tồn kho" : "Stock"}</h2>
            {data.stock.length ? <ul>{data.stock.map(({ sku, store, available }) =>
              <li key={`${sku}:${store}`}><div><strong>{store}</strong><small>{sku}</small></div><span>{available}</span></li>
            )}</ul> : <p>{vi ? "Chưa có tồn kho." : "No inventory recorded."}</p>}
          </section>
        </div>
      </> : <p role="status">{vi ? "Đang tải…" : "Loading…"}</p>}
  </>;
}

export function Admin({ locale }: { locale: Locale }) {
  const vi = locale === "vi";
  const [light, setLight] = useState(() => localStorage.getItem("tori-admin-theme") !== "dark");
  const [profile, setProfile] = useState<Profile | null>();
  const [error, setError] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    void request<Profile>("/me", { signal: controller.signal }).then(setProfile, (failure) => {
      if (!controller.signal.aborted) {
        setProfile(null);
        if (!(failure instanceof RequestError) || failure.status !== 401) setError(true);
      }
    });
    return () => controller.abort();
  }, []);
  useEffect(() => localStorage.setItem("tori-admin-theme", light ? "light" : "dark"), [light]);

  async function signIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError(false);
    try {
      setProfile(await request<Profile>("/auth/login", {
        method: "POST", body: JSON.stringify({ email: form.get("email"), password: form.get("password") }),
      }));
    } catch {
      setError(true);
    } finally {
      setBusy(false);
    }
  }

  async function signOut() {
    setBusy(true);
    setError(false);
    try {
      await request("/logout", { method: "POST" });
      setProfile(null);
    } catch {
      setError(true);
    } finally {
      setBusy(false);
    }
  }

  const allowed = profile?.role === "admin" || profile?.role === "staff";
  return <div className="admin-shell" data-admin-theme={light ? "light" : "dark"}>
    <aside className="admin-sidebar">
      <BrandLink to="/admin" />
      <nav aria-label={vi ? "Quản trị" : "Administration"}>
        {allowed && <Link to="/admin/products">{vi ? "Sản phẩm" : "Products"}</Link>}
        <Link to="/">{vi ? "Cửa hàng" : "View shop"} ↗</Link>
      </nav>
      <div className="admin-appearance">
        <button aria-pressed={!light} onClick={() => setLight(!light)}>{vi ? "Giao diện tối" : "Dark theme"}</button>
        <BirdControls locale={locale} />
      </div>
    </aside>
    <main className="admin-main">
      {profile && <div className="admin-account">
        <span>{profile.email}</span>
        <button disabled={busy} onClick={() => void signOut()}>{vi ? "Đăng xuất" : "Sign out"}</button>
      </div>}
      {profile === undefined ? <p role="status">{vi ? "Đang tải…" : "Loading…"}</p>
        : profile === null ? <form className="admin-panel admin-login" onSubmit={(event) => void signIn(event)}>
          <h1>{vi ? "Đăng nhập quản trị" : "Workspace sign-in"}</h1>
          <label>Email<input name="email" type="email" autoComplete="username" required /></label>
          <label>{vi ? "Mật khẩu" : "Password"}<input name="password" type="password" autoComplete="current-password" required /></label>
          <button className="inverse" disabled={busy}>{vi ? "Đăng nhập" : "Sign in"}</button>
        </form> : !allowed ? <h1>{vi ? "Bạn không có quyền truy cập" : "Access denied"}</h1> : <Routes>
          <Route path="/admin" element={<Navigate to="/admin/products" replace />} />
          <Route path="/admin/products" element={<ProductList locale={locale} />} />
          <Route path="/admin/products/:slug" element={<ProductEditor locale={locale} role={profile.role} />} />
          <Route path="*" element={<Navigate to="/admin/products" replace />} />
        </Routes>}
      {error && <p role="status">{vi ? "Không thể hoàn tất yêu cầu." : "Could not complete the request."}</p>}
    </main>
    <SiteFooter admin />
  </div>;
}
