import { Link } from "react-router";
import type { Locale } from "./api";
import { BrandLink } from "./bird-mark";

export function SiteFooter({ admin = false, locale = "vi" }: { admin?: boolean; locale?: Locale }) {
  return <footer className="site-footer flex flex-wrap items-center gap-x-6 gap-y-2">
    <BrandLink to={admin ? "/admin" : "/"} logo={false} />
    {!admin && <Link to="/journal">{locale === "vi" ? "Nhật ký" : "Journal"}</Link>}
  </footer>;
}
