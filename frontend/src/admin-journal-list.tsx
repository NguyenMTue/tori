import { Link } from "react-router";
import type { Locale } from "./api";
import { Button } from "./components/ui/button";
import { JournalLoad, journalState, useJournal, type JournalRow } from "./journal";

export function AdminJournalList({ locale }: { locale: Locale }) {
  const vi = locale === "vi";
  const result = useJournal<JournalRow[]>("/admin/journal");
  return <section className="space-y-4">
    <div className="flex flex-wrap items-center justify-between gap-3">
      <h1>{vi ? "Nhật ký" : "Journal"}</h1>
      <Button variant="outline" render={<Link to="/admin/journal/edit" />}>{vi ? "Tạo bản nháp" : "New draft"}</Button>
    </div>
    {!result?.data ? <JournalLoad locale={locale} error={result?.error} /> : result.data.length === 0
      ? <p>{vi ? "Chưa có bài viết." : "No articles yet."}</p>
      : <ul className="admin-product-list">{result.data.map((post) => <li key={post.slug}>
        <Link to={`/admin/journal/edit/${post.slug}`}>
          <strong>{(vi ? post.title_vi : post.title_en) || post.slug}</strong>
          <span>{journalState(locale, post.state)}</span>
        </Link>
      </li>)}</ul>}
  </section>;
}
