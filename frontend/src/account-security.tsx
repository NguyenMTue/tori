import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router";
import type { Locale } from "./api";
import { Button } from "./components/ui/button";
import { Input } from "./components/ui/input";
import { request, RequestError, useAdminData } from "./staff-request";

/** One action at a time, its result in words, and the sign-in page once the session has ended. */
function useAction(locale: Locale) {
  const vi = locale === "vi";
  const navigate = useNavigate();
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<{ text: string; failed?: boolean }>();
  async function run(action: () => Promise<string>, reasons: Record<number, string> = {}) {
    if (busy) return;
    setBusy(true);
    setNotice(undefined);
    try {
      setNotice({ text: await action() });
    } catch (error) {
      const status = error instanceof RequestError ? error.status : 0;
      if (status === 401) navigate("/account/login", { replace: true });
      setNotice({ failed: true, text: reasons[status] ?? (status === 429
        ? (vi ? "Bạn đã thử quá nhiều lần. Hãy đợi rồi thử lại." : "Too many tries. Wait a while and try again.")
        : (vi ? "Không thể hoàn tất. Hãy thử lại." : "Could not complete this. Try again.")) });
    } finally {
      setBusy(false);
    }
  }
  return { busy, run, message: notice && <p role={notice.failed ? "alert" : "status"}>{notice.text}</p> };
}

function LoadState({ locale, error }: { locale: Locale; error?: boolean }) {
  const vi = locale === "vi";
  return error
    ? <p role="alert">{vi ? "Không tải được phần này." : "Could not load this part."} <Link to="/account/login">{vi ? "Đăng nhập lại" : "Sign in again"}</Link></p>
    : <p role="status">{vi ? "Đang tải…" : "Loading…"}</p>;
}

function PasswordSection({ locale, onChanged }: { locale: Locale; onChanged: () => void }) {
  const vi = locale === "vi";
  const { busy, run, message } = useAction(locale);
  const { data, error } = useAdminData<{ set: boolean }>("/me/password");

  function change(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const body = JSON.stringify(Object.fromEntries(new FormData(form)));
    void run(async () => {
      await request("/me/password", { method: "POST", body });
      form.reset();
      onChanged();
      return vi ? "Đã đổi mật khẩu. Các thiết bị khác đã bị đăng xuất và bạn sẽ nhận được email báo." : "Password changed. Other devices were signed out and a notice is on its way by email.";
    }, { 400: vi ? "Mật khẩu hiện tại chưa đúng." : "The current password is not right." });
  }

  return <section aria-labelledby="password-title">
    <h2 id="password-title">{vi ? "Mật khẩu" : "Password"}</h2>
    {message}
    {!data ? <LoadState locale={locale} error={error} /> : data.set ? <form onSubmit={change}>
      <label>{vi ? "Mật khẩu hiện tại" : "Current password"}<Input type="password" name="current_password" autoComplete="current-password" required maxLength={256} /></label>
      <label>{vi ? "Mật khẩu mới (ít nhất 12 ký tự)" : "New password (at least 12 characters)"}<Input type="password" name="password" autoComplete="new-password" required minLength={12} maxLength={256} /></label>
      <Button type="submit" disabled={busy}>{vi ? "Đổi mật khẩu" : "Change password"}</Button>
    </form> : <>
      <p>{vi ? "Bạn đăng nhập bằng Google hoặc Facebook nên chưa có mật khẩu. Để đặt mật khẩu, hãy mở liên kết gửi đến email của bạn, rồi đăng nhập lại." : "You sign in with Google or Facebook, so you have no password. To set one, open the link we send to your email address, then sign in again."}</p>
      <Button disabled={busy} onClick={() => void run(async () => {
        await request("/me/password/link", { method: "POST" });
        return vi ? "Đã gửi liên kết. Liên kết dùng được trong 30 phút." : "Link sent. It works for 30 minutes.";
      })}>{vi ? "Gửi liên kết đặt mật khẩu" : "Email me a link"}</Button>
    </>}
  </section>;
}

type Device = { id: string; browser: string | null; system: string | null; created_at: string; last_used_at: string; current: boolean };

function SessionSection({ locale }: { locale: Locale }) {
  const vi = locale === "vi";
  const { busy, run, message } = useAction(locale);
  const { data, error, setData } = useAdminData<Device[]>("/me/sessions");
  const time = (value: string) => new Intl.DateTimeFormat(vi ? "vi-VN" : "en-US", { dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Ho_Chi_Minh" }).format(new Date(value));
  const name = ({ browser, system }: Device) => [browser, system].filter(Boolean).join(vi ? " trên " : " on ") || (vi ? "Thiết bị không rõ" : "Unknown device");

  const end = (id?: string) => void run(async () => {
    // 404: that session has ended already, which is what was asked for.
    await request(id ? `/me/sessions/${id}` : "/me/sessions", { method: "DELETE" }).catch((failure: unknown) => {
      if (!(failure instanceof RequestError && failure.status === 404)) throw failure;
    });
    setData(data!.filter((device) => device.current || (id && device.id !== id)));
    return id ? (vi ? "Đã đăng xuất thiết bị đó." : "That device was signed out.") : (vi ? "Đã đăng xuất mọi thiết bị khác." : "All other devices were signed out.");
  });

  return <section aria-labelledby="sessions-title">
    <h2 id="sessions-title">{vi ? "Thiết bị đang đăng nhập" : "Signed-in devices"}</h2>
    {message}
    {!data ? <LoadState locale={locale} error={error} /> : <>
      <ul className="account-sessions">{data.map((device) => <li key={device.id}>
        <strong>{name(device)}</strong>
        {device.current && <span>{vi ? "Thiết bị này" : "This device"}</span>}
        <span>{vi ? "Đăng nhập" : "Signed in"}: {time(device.created_at)}</span>
        <span>{vi ? "Dùng lần cuối" : "Last used"}: {time(device.last_used_at)}</span>
        {!device.current && <Button variant="outline" disabled={busy} aria-label={`${vi ? "Đăng xuất" : "Sign out"}: ${name(device)}, ${time(device.created_at)}`} onClick={() => end(device.id)}>{vi ? "Đăng xuất" : "Sign out"}</Button>}
      </li>)}</ul>
      {data.length > 1 && <Button variant="outline" disabled={busy} onClick={() => end()}>{vi ? "Đăng xuất mọi thiết bị khác" : "Sign out all other devices"}</Button>}
    </>}
  </section>;
}

async function download() {
  const response = await fetch("/api/me/export", { method: "POST", cache: "no-store" });
  if (!response.ok) throw new RequestError(response.status);
  const link = document.createElement("a");
  link.href = URL.createObjectURL(await response.blob());
  link.download = "tori-data.json";
  link.click();
  URL.revokeObjectURL(link.href);
}

function DataSection({ locale }: { locale: Locale }) {
  const vi = locale === "vi";
  const { busy, run, message } = useAction(locale);
  return <section aria-labelledby="data-title">
    <h2 id="data-title">{vi ? "Tải dữ liệu của tôi" : "Download my data"}</h2>
    <p>{vi ? "Một tệp JSON gồm hồ sơ, địa chỉ, đơn hàng, lịch hẹn, đánh giá, tin nhắn hỗ trợ, điểm thưởng và cấu hình xe đã lưu. Tệp được tạo khi bạn bấm và chúng tôi không giữ bản sao." : "One JSON file with your profile, addresses, orders, bookings, reviews, support messages, reward points and saved setups. It is made when you ask, and we keep no copy."}</p>
    {message}
    <Button disabled={busy} onClick={() => void run(async () => {
      await download();
      return vi ? "Đã tải tệp. Hãy cất tệp ở nơi chỉ bạn mở được." : "File downloaded. Keep it where only you can open it.";
    }, { 429: vi ? "Bạn vừa tải nhiều lần. Hãy thử lại sau 30 phút." : "You have downloaded it several times just now. Try again in 30 minutes." })}>{vi ? "Tải dữ liệu" : "Download data"}</Button>
  </section>;
}

export function AccountSecurity({ locale }: { locale: Locale }) {
  const vi = locale === "vi";
  const { data: profile } = useAdminData<{ role: string }>("/me");
  const [passwordChanges, setPasswordChanges] = useState(0);
  return <div className="account-panel">
    <h1>{vi ? "Bảo mật và dữ liệu" : "Security and data"}</h1>
    <Link to="/account">{vi ? "Về tài khoản" : "Back to your account"}</Link>
    <PasswordSection locale={locale} onChanged={() => setPasswordChanges((count) => count + 1)} />
    <SessionSection key={passwordChanges} locale={locale} />
    {profile?.role === "customer" && <DataSection locale={locale} />}
  </div>;
}
