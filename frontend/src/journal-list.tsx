import { Link } from "react-router";
import type { Locale } from "./api";
import { Card, CardContent, CardHeader, CardTitle } from "./components/ui/card";
import { JournalLoad, useJournal, useJournalMetadata, type ArticleSummary } from "./journal";

export function JournalList({ locale }: { locale: Locale }) {
  const vi = locale === "vi";
  const title = vi ? "Nhật ký" : "Journal";
  const description = vi ? "Đọc các bài viết trong nhật ký Tori." : "Read the latest articles in the Tori journal.";
  const result = useJournal<ArticleSummary[]>(`/journal?locale=${locale}`);
  useJournalMetadata(title, description);
  return <section className="space-y-6">
    <h1>{title}</h1>
    {!result?.data ? <JournalLoad locale={locale} error={result?.error} /> : result.data.length === 0
      ? <p>{vi ? "Chưa có bài viết." : "No articles yet."}</p>
      : <ul className="grid max-w-5xl grid-cols-1 gap-4 p-0 sm:grid-cols-2">
        {result.data.map((post) => <li key={post.slug} className="list-none">
          <Card className="h-full wrap-anywhere">
            <CardHeader><CardTitle><Link to={`/journal/${post.slug}`}>{post.title}</Link></CardTitle></CardHeader>
            <CardContent>{post.description}</CardContent>
          </Card>
        </li>)}
      </ul>}
  </section>;
}
