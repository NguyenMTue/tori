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

function PasswordSection({ locale }: { locale: Locale }) {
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

export function AccountSecurity({ locale }: { locale: Locale }) {
  const vi = locale === "vi";
  return <div className="account-panel">
    <h1>{vi ? "Bảo mật" : "Security"}</h1>
    <Link to="/account">{vi ? "Về tài khoản" : "Back to your account"}</Link>
    <PasswordSection locale={locale} />
  </div>;
}
