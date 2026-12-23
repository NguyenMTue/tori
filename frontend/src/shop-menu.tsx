import type { KeyboardEvent } from "react";
import { createPortal } from "react-dom";
import { Link, NavLink } from "react-router";
import { useListFocus } from "@astryxdesign/core/hooks";
import type { Locale } from "./api";

export const gearEntries = [
  ["riding-gear", { vi: "Đồ đi xe", en: "Riding gear" }],
  ["parts-tools", { vi: "Phụ tùng & dụng cụ", en: "Parts & tools" }],
] as const;

export const entries = [
  ["bikes", { vi: "Xe đạp", en: "Bikes" }],
  ...gearEntries,
  ["workshop", { vi: "Xưởng", en: "Workshop" }],
  ["stores", { vi: "Cửa hàng", en: "Stores" }],
  ["launch", { vi: "Bình chọn", en: "Vote" }],
  ["account", { vi: "Tài khoản", en: "Account" }],
] as const;

// The phone menu lists every entry; the wide header keeps the account beside the cart and voting in the footer.
export function ShopMenu({ locale }: { locale: Locale }) {
  return <nav aria-label={locale === "vi" ? "Danh mục cửa hàng" : "Shop navigation"}>
    {entries.filter(([path]) => path !== "launch" && path !== "account").map(([path, name]) => <NavLink key={path} to={`/${path}`}>{name[locale]}</NavLink>)}
  </nav>;
}

/** The entries over the whole phone screen. The browser's own popover opens, closes on Escape and gives the focus back. */
export function PhoneMenu({ locale }: { locale: Locale }) {
  const { listRef, handleKeyDown, focusFirst } = useListFocus<HTMLDivElement>();
  const label = locale === "vi" ? "Mở menu" : "Open menu";
  const close = () => listRef.current?.hidePopover();
  const keys = (event: KeyboardEvent) => {
    if (event.key === "Tab") close();
    else handleKeyDown(event);
  };
  return <div className="phone-menu">
    <button type="button" popoverTarget="phone-menu" aria-haspopup="menu" aria-label={label}>
      <svg viewBox="0 0 24 24" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" aria-hidden="true"><path d="M3 8h18M3 16h18" /></svg>
    </button>
    {createPortal(<div ref={listRef} id="phone-menu" popover="auto" role="menu" aria-label={label} className="phone-menu-popup"
      onKeyDown={keys} onToggle={(event) => { if (event.newState === "open") focusFirst(); }}>
      {entries.map(([path, name]) => <Link key={path} role="menuitem" to={`/${path}`} onClick={close}>{name[locale]}</Link>)}
      {/* Keyboard and screen-reader users close the menu with Escape. */}
      <button type="button" tabIndex={-1} onClick={close}>{locale === "vi" ? "Đóng" : "Close"}</button>
    </div>, document.body)}
  </div>;
}
