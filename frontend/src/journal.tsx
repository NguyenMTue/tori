import { Fragment, useEffect, useState } from "react";
import { Link } from "react-router";
import type { Locale } from "./api";
import { request, RequestError } from "./staff-request";

export type JournalCopy = { title: string; description: string; body: string };
export type Cover = { product_id: number; url: string };
export type Photo = Cover & { product_slug: string };
export type JournalState = "draft" | "published" | "archived";
export type JournalPost = {
  slug: string; state: JournalState; revision: number; vi: JournalCopy; en: JournalCopy; cover: Cover | null;
};
export type JournalRow = Pick<JournalPost, "slug" | "state"> & { title_vi: string; title_en: string };
export type ArticleSummary = Pick<JournalCopy, "title" | "description"> & { slug: string; published_at: string };
export type Article = ArticleSummary & Pick<JournalCopy, "body"> & { cover_url: string | null };

export function useJournal<T>(path: string | null) {
  const [result, setResult] = useState<{ path: string; data?: T; error?: number }>();
  useEffect(() => {
    if (!path) return;
    const controller = new AbortController();
    void request<T>(path, { signal: controller.signal, cache: "no-store" }).then((data) => {
      if (!controller.signal.aborted) setResult({ path, data });
    }, (error: unknown) => {
      if (!controller.signal.aborted) setResult({ path, error: error instanceof RequestError ? error.status : 0 });
    });
    return () => controller.abort();
  }, [path]);
  return result?.path === path ? result : undefined;
}

export function JournalLoad({ locale, error }: { locale: Locale; error?: number }) {
  const vi = locale === "vi";
  if (error === 404) return <p role="status">{vi ? "Không tìm thấy bài viết." : "Article not found."}</p>;
  if (error !== undefined) return <p role="alert">{vi ? "Không tải được nhật ký. Hãy tải lại trang." : "Could not load the journal. Reload the page to try again."}</p>;
  return <p role="status">{vi ? "Đang tải…" : "Loading…"}</p>;
}

export function journalState(locale: Locale, state: JournalState) {
  return locale === "vi" ? { draft: "Bản nháp", published: "Đã xuất bản", archived: "Đã lưu trữ" }[state]
    : { draft: "Draft", published: "Published", archived: "Archived" }[state];
}

export function useJournalMetadata(title: string, description: string) {
  useEffect(() => {
    const originalTitle = document.title;
    const meta = document.createElement("meta");
    document.title = `${title} | Tori`;
    meta.name = "description";
    meta.content = description;
    document.head.append(meta);
    return () => {
      document.title = originalTitle;
      meta.remove();
    };
  }, [title, description]);
}

// Only [text](/page) and [text](https://…) become links; everything else stays plain text.
function linked(line: string) {
  return line.split(/(\[[^\]]+\]\((?:\/(?!\/)|https:\/\/)[^\s()]*\))/).map((part, i) => {
    if (i % 2 === 0) return part;
    const [, label, url] = /^\[([^\]]+)\]\((.+)\)$/.exec(part)!;
    return url.startsWith("/")
      ? <Link key={i} className="underline" to={url}>{label}</Link>
      : <a key={i} className="underline" href={url} rel="noreferrer">{label}</a>;
  });
}

export function JournalBody({ copy, cover }: { copy: JournalCopy; cover?: string | null }) {
  return <article className="max-w-3xl space-y-5 wrap-anywhere">
    <h1>{copy.title}</h1>
    {copy.description && <p className="text-muted-foreground">{copy.description}</p>}
    {cover && <img src={cover} alt="" referrerPolicy="no-referrer" className="w-full rounded-lg" />}
    <div className="whitespace-pre-wrap">{copy.body.split("\n").map((line, i, lines) => line.startsWith("## ")
      ? <h2 key={i}>{line.slice(3)}</h2>
      // A heading is a block already, so the blank line under it would double the gap.
      : !line && lines[i - 1]?.startsWith("## ") ? null
      : <Fragment key={i}>{linked(line)}{"\n"}</Fragment>)}</div>
  </article>;
}
