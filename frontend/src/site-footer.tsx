import { Link } from "react-router";
import type { Locale } from "./api";
import { PointerControl } from "./bird-controls";
import { BrandLink } from "./bird-mark";

const links = [
  ["bench", { vi: "Ráp thử", en: "Ride Bench" }],
  ["fit", { vi: "Tìm cỡ xe", en: "Find my fit" }],
  ["compare", { vi: "So sánh xe", en: "Compare bikes" }],
  ["launch", { vi: "Bình chọn", en: "Vote" }],
  ["me/bikes", { vi: "Xe của tôi", en: "My bikes" }],
  ["journal", { vi: "Nhật ký", en: "Journal" }],
] as const;

export function SiteFooter({ admin = false, locale = "vi" }: { admin?: boolean; locale?: Locale }) {
  if (admin) return <footer className="site-footer"><BrandLink to="/admin" logo={false} /></footer>;
  return <footer className="site-footer">
    <div className="footer-links">
      <BrandLink to="/" logo={false} />
      {links.map(([path, name]) => <Link key={path} to={`/${path}`}>{name[locale]}</Link>)}
      <PointerControl locale={locale} />
    </div>
    <p>{locale === "vi"
      ? "Giá có dấu ≈ được quy đổi từ giá hãng công bố ở nước ngoài, chưa gồm thuế và vận chuyển. Ảnh sản phẩm của các hãng."
      : "Prices marked ≈ are converted from the maker’s price abroad, before tax and shipping. Product photos belong to the brands."}</p>
  </footer>;
}
