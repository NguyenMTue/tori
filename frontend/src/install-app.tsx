import { useState, useSyncExternalStore } from "react";
import type { Locale } from "./api";

/** Not in the DOM types: only Chromium browsers send it. */
export type InstallOffer = Event & { prompt: () => Promise<unknown> };

const hidden = "tori-install-hidden";
let offer: InstallOffer | undefined;
const listeners = new Set<() => void>();
const keep = (next?: InstallOffer) => { offer = next; listeners.forEach((listener) => listener()); };

// Listened for from the start: the browser may offer before the footer is drawn, and offers only once.
window.addEventListener("beforeinstallprompt", (event) => {
  // On a desk page the offer is for the desk app, see desk-app.tsx.
  if (/^\/admin(\/|$)/i.test(location.pathname)) return;
  event.preventDefault();
  keep(event as InstallOffer);
});
window.addEventListener("appinstalled", () => keep());
void navigator.serviceWorker?.register("/shop-sw.js").catch(() => { /* only the offline page is missing */ });

const subscribe = (listener: () => void) => { listeners.add(listener); return () => { listeners.delete(listener); }; };

/** A quiet line in the footer: a button where the browser can install the shop, a hint on an iPhone or iPad, which cannot be asked. */
export function InstallApp({ locale }: { locale: Locale }) {
  const current = useSyncExternalStore(subscribe, () => offer);
  const [closed, setClosed] = useState(() => localStorage.getItem(hidden) !== null);
  // An iPad calls itself a Mac, but no Mac has a touch screen.
  const apple = /iPhone|iPod|iPad/.test(navigator.userAgent) || navigator.userAgent.includes("Macintosh") && navigator.maxTouchPoints > 1;
  const installed = matchMedia("(display-mode: standalone)").matches || (navigator as { standalone?: boolean }).standalone;
  if (closed || installed || !(current || apple)) return null;
  const vi = locale === "vi";
  // The line leaves the page with its button, so the keyboard goes back to the top of the footer.
  const leave = (button: HTMLElement) => button.closest("footer")?.querySelector("a")?.focus();
  return <div className="install-app">
    {current
      ? <button type="button" onClick={(event) => { leave(event.currentTarget); keep(); void current.prompt(); }}>{vi ? "Cài ứng dụng" : "Install app"}</button>
      : <p>{vi ? "Cài trên iPhone, iPad: trong Safari, bấm Chia sẻ rồi chọn “Thêm vào MH chính”." : "Install on iPhone or iPad: in Safari, tap Share, then “Add to Home Screen”."}</p>}
    <button type="button" aria-label={vi ? "Ẩn lời mời cài" : "Hide install offer"} onClick={(event) => { leave(event.currentTarget); localStorage.setItem(hidden, ""); setClosed(true); }}>{vi ? "Ẩn" : "Hide"}</button>
  </div>;
}
