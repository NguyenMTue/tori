import { Switch } from "@base-ui/react/switch";
import { StrictMode, useCallback, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Link, Route, Routes, useParams } from "react-router";

import { formatPrice, getBike, getBikes } from "./api";
import type { Currency, Locale } from "./api";
import "./tokens.css";

const messages = {
  vi: {
    bikes: "Xe đạp", language: "Ngôn ngữ", dark: "Giao diện tối", demo: "Mẫu thử",
    loading: "Đang tải…", error: "Không thể tải dữ liệu.", empty: "Chưa có xe đạp.",
    unknown: "Không tìm thấy trang.", usdUnavailable: "Chưa có giá USD.",
    stock: (n: number) => `Còn ${n} xe`,
  },
  en: {
    bikes: "Bicycles", language: "Language", dark: "Dark theme", demo: "Demo",
    loading: "Loading…", error: "Could not load data.", empty: "No bicycles available.",
    unknown: "Page not found.", usdUnavailable: "USD pricing is unavailable.",
    stock: (n: number) => `${n} in stock`,
  },
};

type Resource<T> = { status: "loading" | "error" } | { status: "ready"; data: T };

function useResource<T>(load: (signal: AbortSignal) => Promise<T>) {
  const [resource, setResource] = useState<Resource<T>>({ status: "loading" });
  useEffect(() => {
    const controller = new AbortController();
    setResource({ status: "loading" });
    void load(controller.signal).then(
      (data) => {
        if (!controller.signal.aborted) setResource({ status: "ready", data });
      },
      () => {
        if (!controller.signal.aborted) setResource({ status: "error" });
      },
    );
    return () => controller.abort();
  }, [load]);
  return resource;
}

type Display = { locale: Locale; currency: Currency };

function Price({ value, locale, currency }: Display & { value: number }) {
  return currency === "VND"
    ? formatPrice(value, locale, currency)
    : messages[locale].usdUnavailable;
}

function Catalogue({ locale, currency }: Display) {
  const copy = messages[locale];
  const result = useResource(useCallback((signal) => getBikes(locale, signal), [locale]));
  return (
    <>
      <h1>{copy.bikes}</h1>
      {result.status === "ready" ? (
        result.data.length ? (
          <ul className="inventory">
            {result.data.map((bike) => (
              <li key={bike.slug}>
                <Link to={`/bikes/${encodeURIComponent(bike.slug)}`}>{bike.name}</Link>
                {bike.demo && <small>{copy.demo}</small>}
                <span><Price value={bike.from_price_vnd} locale={locale} currency={currency} /></span>
                <span>{copy.stock(bike.available)}</span>
              </li>
            ))}
          </ul>
        ) : <p>{copy.empty}</p>
      ) : <p role="status">{copy[result.status]}</p>}
    </>
  );
}

function BikePage({ locale, currency }: Display) {
  const { slug = "" } = useParams();
  const copy = messages[locale];
  const result = useResource(useCallback((signal) => getBike(slug, locale, signal), [slug, locale]));
  if (result.status !== "ready") return <p role="status">{copy[result.status]}</p>;
  const bike = result.data;
  return (
    <>
      <h1>{bike.name}</h1>
      {bike.demo && <small>{copy.demo}</small>}
      <p>{bike.description}</p>
      <ul className="inventory">
        {bike.variants.map((variant) => (
          <li key={variant.sku}>
            <strong>{variant.size}</strong>
            <span><Price value={variant.price_vnd} locale={locale} currency={currency} /></span>
            <span>{copy.stock(variant.available)}</span>
          </li>
        ))}
      </ul>
    </>
  );
}

function App() {
  const [locale, setLocale] = useState<Locale>(
    () => localStorage.getItem("tori-locale") === "en" ? "en" : "vi",
  );
  const [dark, setDark] = useState(() => localStorage.getItem("tori-theme") === "dark");
  const currency = locale === "vi" ? "VND" : "USD";
  const copy = messages[locale];

  useEffect(() => {
    document.documentElement.lang = locale;
    localStorage.setItem("tori-locale", locale);
  }, [locale]);
  useEffect(() => {
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    localStorage.setItem("tori-theme", dark ? "dark" : "light");
  }, [dark]);

  return (
    <>
      <header>
        <nav><Link to="/">Tori</Link><Link to="/bikes">{copy.bikes}</Link></nav>
        <div className="settings">
          <label>
            {copy.language}
            <select value={locale} onChange={(event) => setLocale(event.target.value === "en" ? "en" : "vi")}>
              <option value="vi">Tiếng Việt · VND</option>
              <option value="en">English · USD</option>
            </select>
          </label>
          <label className="theme">
            <Switch.Root className="switch" aria-label={copy.dark} checked={dark} onCheckedChange={setDark}>
              <Switch.Thumb className="thumb" />
            </Switch.Root>
            {copy.dark}
          </label>
        </div>
      </header>
      <main>
        <Routes>
          <Route index element={<Catalogue locale={locale} currency={currency} />} />
          <Route path="/bikes" element={<Catalogue locale={locale} currency={currency} />} />
          <Route path="/bikes/:slug" element={<BikePage locale={locale} currency={currency} />} />
          <Route path="*" element={<h1>{copy.unknown}</h1>} />
        </Routes>
      </main>
    </>
  );
}

const root = document.getElementById("root");
if (!root) throw new Error("Missing app root");

createRoot(root).render(
  <StrictMode>
    <BrowserRouter><App /></BrowserRouter>
  </StrictMode>,
);
