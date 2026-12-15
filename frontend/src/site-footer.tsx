import { Link } from "react-router";

export function SiteFooter({ admin = false }: { admin?: boolean }) {
  return <footer className="site-footer">
    <Link className="wordmark" to={admin ? "/admin" : "/"}>Tori</Link>
  </footer>;
}
