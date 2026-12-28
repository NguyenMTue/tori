import { useEffect, useState, type FormEvent } from "react";
import { createRoot } from "react-dom/client";
import { MemoryRouter, Navigate, Route, Routes } from "react-router";
import { CounterSales } from "./counter";
import { CounterReceipt } from "./counter-receipt";
import { Button } from "./components/ui/button";
import { Input } from "./components/ui/input";
import { Label } from "./components/ui/label";
import { request, RequestError } from "./staff-request";
import { LoadStatus } from "./staff-desk-controls";
import { useTheme } from "./use-theme";
import "./staff-desk.css";
import "./tokens.css";
import "virtual:theme.css";
import "./motion.css";

type Profile = { email: string; role: string };

function DeskApp() {
  const [locale, setLocale] = useState<"vi" | "en">("vi");
  const [profile, setProfile] = useState<Profile | null>();
  const [problem, setProblem] = useState<"connection" | "login" | "request">();
  const [busy, setBusy] = useState(false);
  const { dark, setDark } = useTheme(true);
  const vi = locale === "vi";
  const allowed = profile?.role === "admin" || profile?.role === "staff";

  useEffect(() => { document.documentElement.lang = locale; }, [locale]);
  useEffect(() => {
    const controller = new AbortController();
    void request<Profile>("/me", { signal: controller.signal }).then(setProfile, (failure: unknown) => {
      if (controller.signal.aborted) return;
      setProfile(null);
      if (!(failure instanceof RequestError && failure.status === 401)) setProblem("connection");
    });
    return () => controller.abort();
  }, []);

  async function signIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const fields = new FormData(form);
    const body = JSON.stringify({ email: fields.get("email"), password: fields.get("password") });
    form.reset();
    setBusy(true);
    setProblem(undefined);
    try {
      setProfile(await request<Profile>("/auth/login", { method: "POST", body }));
    } catch (failure) {
      setProblem(failure instanceof RequestError ? "login" : "connection");
    } finally {
      setBusy(false);
    }
  }

  async function signOut() {
    setBusy(true);
    setProblem(undefined);
    try {
      await request("/logout", { method: "POST" });
      setProfile(null);
    } catch (failure) {
      setProblem(failure instanceof RequestError ? "request" : "connection");
    } finally {
      setBusy(false);
    }
  }

  return <div className="admin-shell staff-panels" data-admin-theme={dark ? "dark" : "light"}>
    <main id="main" className="staff-panels">
      <header className="staff-actions counter-screen">
        <strong>Tori · {vi ? "Quầy bán hàng" : "Counter"}</strong>
        <Button variant="outline" lang={vi ? "en" : "vi"} onClick={() => setLocale(vi ? "en" : "vi")}>{vi ? "English" : "Tiếng Việt"}</Button>
        <Button variant="outline" onClick={() => setDark(!dark)}>{dark ? (vi ? "Giao diện sáng" : "Light theme") : (vi ? "Giao diện tối" : "Dark theme")}</Button>
        {profile && <Button variant="outline" disabled={busy} onClick={() => void signOut()}>{vi ? "Đăng xuất" : "Sign out"}</Button>}
      </header>
      {problem && <p role="alert">{problem === "connection" ? (vi ? "Không kết nối được với cửa hàng." : "Could not connect to the shop.") : problem === "login" ? (vi ? "Không thể đăng nhập." : "Could not sign in.") : (vi ? "Không thể hoàn tất yêu cầu." : "Could not complete the request.")}</p>}
      {profile === undefined ? <LoadStatus locale={locale} error={false} /> : profile === null ?
        <section className="admin-panel">
          <h1>{vi ? "Đăng nhập quầy bán hàng" : "Sign in to the counter"}</h1>
          <form className="staff-panels" onSubmit={signIn}>
            <Label>Email<Input name="email" type="email" autoComplete="username" maxLength={254} required /></Label>
            <Label>{vi ? "Mật khẩu" : "Password"}<Input name="password" type="password" autoComplete="off" maxLength={256} required /></Label>
            <Button type="submit" disabled={busy}>{vi ? "Đăng nhập" : "Sign in"}</Button>
          </form>
        </section> : allowed ? <Routes>
          <Route path="/admin/counter" element={<CounterSales locale={locale} email={profile.email} admin={profile.role === "admin"} desktop />} />
          <Route path="/admin/orders/:orderId/receipt" element={<CounterReceipt locale={locale} desktop />} />
          <Route path="*" element={<Navigate to="/admin/counter" replace />} />
        </Routes> : <p role="alert">{vi ? "Chỉ nhân viên được dùng quầy bán hàng." : "The counter is for staff only."}</p>}
    </main>
  </div>;
}

createRoot(document.getElementById("root")!).render(<MemoryRouter initialEntries={["/admin/counter"]}><DeskApp /></MemoryRouter>);
