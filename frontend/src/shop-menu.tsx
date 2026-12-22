import { NavLink } from "react-router";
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

export function ShopMenu({ locale }: { locale: Locale }) {
  return <nav aria-label={locale === "vi" ? "Danh mục cửa hàng" : "Shop navigation"}>
    {entries.map(([path, name]) => <NavLink key={path} to={`/${path}`}>{name[locale]}</NavLink>)}
  </nav>;
}
