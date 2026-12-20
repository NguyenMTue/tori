import { NavLink } from "react-router";
import type { Locale } from "./api";

export const gearEntries = [
  ["riding-gear", { vi: "Đồ đi xe", en: "Riding gear" }],
  ["parts-tools", { vi: "Phụ tùng & dụng cụ", en: "Parts & tools" }],
] as const;

export const comingSoon = [
  ["workshop", { vi: "Xưởng", en: "Workshop" }],
  ["stores", { vi: "Cửa hàng", en: "Stores" }],
] as const;

export const entries = [["bikes", { vi: "Xe đạp", en: "Bikes" }], ...gearEntries, ...comingSoon, ["account", { vi: "Tài khoản", en: "Account" }]] as const;

export function ShopMenu({ locale }: { locale: Locale }) {
  return <nav aria-label={locale === "vi" ? "Danh mục cửa hàng" : "Shop navigation"}>
    {entries.map(([path, name]) => <NavLink key={path} to={`/${path}`}>{name[locale]}</NavLink>)}
  </nav>;
}

export function ComingSoon({ title, locale }: { title: string; locale: Locale }) {
  return <>
    <h1>{title}</h1>
    <p>{locale === "vi" ? "Mục này sẽ sớm ra mắt." : "This section is coming soon."}</p>
  </>;
}
