import { Switch } from "@base-ui/react/switch";
import { StrictMode, useCallback, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Link, Route, Routes, useParams, useSearchParams } from "react-router";

import { formatPrice, getBike, getBikes } from "./api";
import type { BikeCard, Currency, Locale } from "./api";
import { pilotMedia, Poster, Viewer } from "./media";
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

const categories = {
  road: ["Đường trường", "Road"], city: ["Thành phố", "City"], mountain: ["Địa hình", "Trail"],
  gravel: ["Đường sỏi", "Gravel"], hybrid: ["Đa dụng", "Hybrid"], folding: ["Xe gấp", "Folding"],
} as const;

function categoryName(category: string, locale: Locale) {
  return categories[category as keyof typeof categories]?.[locale === "vi" ? 0 : 1] ?? category;
}

function FitPrompt({ locale, children }: { locale: Locale; children: string }) {
  return <Link to="/fit" className="fit-prompt"><strong>Tori</strong><span>{children}</span><span aria-hidden="true">↗</span>
    <span className="sr-only">{locale === "vi" ? "Tìm cỡ xe" : "Find my fit"}</span></Link>;
}

function Home({ locale }: Display) {
  const vi = locale === "vi";
  return <>
    <section className="hero">
      <div className="hero-copy">
        <h1>{vi ? "Tìm chiếc xe dành cho bạn." : "Find your next ride."}</h1>
        <p>{vi ? "Chọn xe hợp với vóc dáng, cung đường và cách bạn thích đạp." : "Find a bike that fits your roads, your body and the way you like to ride."}</p>
        <div className="toolbar">
          <Link className="button inverse" to="/bikes">{vi ? "Khám phá xe" : "Shop bikes"}</Link>
          <Link className="button" to="/fit">{vi ? "Tìm cỡ xe" : "Find my fit"}</Link>
        </div>
        <FitPrompt locale={locale}>{vi ? "Chào bạn! Bạn thường đạp xe ở đâu?" : "Hi! Where do you like to ride?"}</FitPrompt>
      </div>
      <div className="stage hero-stage">
        <Poster path={pilotMedia("demo-road")?.poster_path} name={vi ? "Xe đường trường Gió Sớm" : "First Wind road bike"} locale={locale} eager />
        <Link className="button inverse stage-action" to="/bikes/demo-road">{vi ? "Khám phá Gió Sớm" : "Explore First Wind"}</Link>
      </div>
    </section>
    <section className="collections">
      <h2>{vi ? "Chọn theo cung đường" : "Shop by riding style"}</h2>
      <div className="cards">
        {["road", "city", "mountain"].map((category) => <Link className="card collection" key={category} to={`/bikes?category=${category}`}>
          <Poster path={pilotMedia(`demo-${category}`)?.poster_path} name="" locale={locale} />
          <strong>{categoryName(category, locale)} <span aria-hidden="true">↗</span></strong>
        </Link>)}
      </div>
    </section>
  </>;
}

function CatalogueBike({ bike, locale, currency }: Display & { bike: BikeCard }) {
  const [alternate, setAlternate] = useState(false);
  const media = bike.demo ? pilotMedia(bike.slug) : undefined;
  const vi = locale === "vi";
  return <li className="card">
    <Link className="card-link" to={`/bikes/${encodeURIComponent(bike.slug)}`}>
      <Poster path={alternate ? media?.angle_paths[0] : media?.poster_path} name="" locale={locale} />
      <span className="eyebrow">{categoryName(bike.category, locale)}</span>
      <h2>{bike.name}</h2>
    </Link>
    <strong><Price value={bike.from_price_vnd} locale={locale} currency={currency} /></strong>
    <small>{messages[locale].stock(bike.available)}</small>
    {media && <button onClick={() => setAlternate(!alternate)} aria-pressed={alternate}>{vi ? "Đổi góc nhìn" : "Change angle"}</button>}
  </li>;
}

function Catalogue({ locale, currency }: Display) {
  const copy = messages[locale];
  const vi = locale === "vi";
  const [params, setParams] = useSearchParams();
  const category = params.get("category") ?? "";
  const [size, setSize] = useState("");
  const [price, setPrice] = useState("");
  const [inStock, setInStock] = useState(false);
  const result = useResource(useCallback((signal) => getBikes(locale, signal, {
    ...(category ? { category } : {}),
    ...(size.trim() ? { size: size.trim().toUpperCase() } : {}),
    ...(price ? { max_price_vnd: price } : {}),
    ...(inStock ? { in_stock: "true" } : {}),
  }), [locale, category, size, price, inStock]));
  return <>
    <h1 className="page-title">{vi ? "Khám phá xe đạp." : "Shop bikes."}</h1>
    <div className="toolbar" aria-label={vi ? "Loại xe" : "Bike category"}>
      {["", ...Object.keys(categories)].map((key) => <button key={key} aria-pressed={category === key}
        onClick={() => setParams(key ? { category: key } : {})}>
        {key ? categoryName(key, locale) : vi ? "Tất cả" : "All bikes"}
      </button>)}
    </div>
    <details className="filters">
      <summary>{vi ? "Bộ lọc" : "Filters"}</summary>
      <div className="toolbar">
        <label>{vi ? "Cỡ xe" : "Size"} <input value={size} maxLength={30} onChange={(event) => setSize(event.target.value)} /></label>
        <label>{vi ? "Giá tối đa (VND)" : "Maximum price (VND)"} <input value={price} inputMode="numeric" maxLength={15} onChange={(event) => setPrice(event.target.value.replace(/\D/g, ""))} /></label>
        <label><input type="checkbox" checked={inStock} onChange={(event) => setInStock(event.target.checked)} /> {vi ? "Còn hàng" : "In stock"}</label>
      </div>
    </details>
    {result.status !== "ready" ? <p role="status">{copy[result.status]}</p>
      : result.data.length ? <ul className="cards catalogue">
        {result.data.map((bike) => <CatalogueBike key={bike.slug} bike={bike} locale={locale} currency={currency} />)}
      </ul> : <p>{copy.empty}</p>}
    <FitPrompt locale={locale}>{vi ? "Bạn cần giúp chọn cỡ xe?" : "Need help choosing which size to filter for?"}</FitPrompt>
  </>;
}

function BikePage({ locale, currency }: Display) {
  const { slug = "" } = useParams();
  const copy = messages[locale];
  const vi = locale === "vi";
  const result = useResource(useCallback((signal) => getBike(slug, locale, signal), [slug, locale]));
  const [sku, setSku] = useState("");
  if (result.status !== "ready") return <p role="status">{copy[result.status]}</p>;
  const bike = result.data;
  const variant = bike.variants.find((item) => item.sku === sku) ?? bike.variants.find((item) => item.available > 0) ?? bike.variants[0];
  const media = bike.media ?? (bike.demo ? pilotMedia(bike.slug) : undefined);
  return <>
    <Link className="back-link" to="/bikes">← {copy.bikes}</Link>
    <article className="detail">
      <Viewer key={bike.slug} media={media} name={bike.name} locale={locale} />
      <div className="buy-panel">
        <div className="eyebrow">{categoryName(bike.category, locale)}{bike.demo && ` · ${copy.demo}`}</div>
        <h1>{bike.name}</h1>
        <p>{bike.description}</p>
        {variant && <>
          <p className="price"><Price value={variant.price_vnd} locale={locale} currency={currency} /></p>
          <fieldset className="variants">
            <legend>{vi ? "Cỡ và màu" : "Size and finish"}</legend>
            <div className="toolbar">{bike.variants.map((choice) => <button key={choice.sku}
              aria-pressed={variant.sku === choice.sku} onClick={() => setSku(choice.sku)}>
              {choice.size}{choice.finish !== "standard" && ` · ${choice.finish}`}
            </button>)}</div>
          </fieldset>
          <p role="status">{copy.stock(variant.available)}</p>
          {variant.available > 0 && <details className="purchase">
            <summary className="button inverse">{vi ? "Mua xe" : "Buy bike"}</summary>
            <p>{vi ? "Tính năng mua trực tuyến chưa mở." : "Online purchasing is coming soon."}</p>
          </details>}
        </>}
        <FitPrompt locale={locale}>{vi ? "Bạn cần giúp chọn cỡ xe?" : "Need help choosing a size?"}</FitPrompt>
      </div>
    </article>
  </>;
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
        <nav aria-label={copy.bikes}><Link className="wordmark" to="/">Tori</Link><Link to="/bikes">{copy.bikes}</Link><Link to="/fit">{locale === "vi" ? "Tìm cỡ xe" : "Find my fit"}</Link></nav>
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
          <Route index element={<Home locale={locale} currency={currency} />} />
          <Route path="/bikes" element={<Catalogue locale={locale} currency={currency} />} />
          <Route path="/bikes/:slug" element={<BikePage locale={locale} currency={currency} />} />
          <Route path="/fit" element={<h1>{locale === "vi" ? "Công cụ chọn cỡ xe sắp ra mắt" : "Fit finder coming soon"}</h1>} />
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
