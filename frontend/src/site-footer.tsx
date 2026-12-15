import { BrandLink } from "./bird-mark";

export function SiteFooter({ admin = false }: { admin?: boolean }) {
  return <footer className="site-footer">
    <BrandLink to={admin ? "/admin" : "/"} logo={false} />
  </footer>;
}
