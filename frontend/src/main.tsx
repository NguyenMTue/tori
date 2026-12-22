import { Menu } from "@base-ui/react/menu";
import { StrictMode, useCallback, useEffect, useLayoutEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Link, NavLink, Route, Routes, useLocation, useMatch, useNavigationType, useParams, useSearchParams } from "react-router";

import { formatPrice, getBike, getBikes } from "./api";
import type { BikeCard, BikeDetail, Currency, Locale } from "./api";
import { RateCredit } from "./rate-credit";
import { cataloguePhotos, CataloguePhotoNotice, Poster } from "./media";
import { FitFinder } from "./fit";
import { Admin } from "./admin";
import { Account } from "./account";
import { Assistant, ProductQuestions } from "./assistant";
import { Support } from "./support";
import { ProductReviews } from "./reviews";
import { Bikes, PartViewer } from "./handover";
import { ChatButton } from "./bird-controls";
import { BrandLink } from "./bird-mark";
import { SiteFooter } from "./site-footer";
import { JournalArticle } from "./journal-article";
import { JournalList } from "./journal-list";
import { Workshop, WorkshopBooking } from "./workshop";
import { ShopMenu, entries, gearEntries } from "./shop-menu";
import { GearCatalogue, GearPage } from "./gear";
import { AddToCart, CartPage, CartProvider, CartTray } from "./cart";
import { CheckoutPage } from "./checkout";
import { cardConfirmation } from "./card-confirmation";
import { CustomerOrder } from "./customer-order";
import { Stores } from "./stores";
import { Launch } from "./launch";
import { useTheme } from "./use-theme";
import { RideBench } from "./ride-bench";
import { Home } from "./home";
import { Button } from "./components/ui/button";
import { Input } from "./components/ui/input";
import { NativeSelect, NativeSelectOption } from "./components/ui/native-select";
import { Sheet, SheetClose, SheetContent, SheetFooter, SheetHeader, SheetTitle, SheetTrigger } from "./components/ui/sheet";
import { Switch } from "./components/ui/switch";
import "./tokens.css";
import "./bench.css";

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

function shopPrice(vnd: number | null, usd: number | null, { locale, currency }: Display) {
  if (vnd == null) return locale === "vi" ? "Giá chưa xác minh" : "Price unverified";
  const value = currency === "VND" ? vnd : usd;
  return value == null ? messages[locale].usdUnavailable : formatPrice(value, locale, currency);
}

const categories = {
  road: ["Đường trường", "Road"], city: ["Thành phố", "City"], mtb: ["Địa hình", "Trail"],
  gravel: ["Đường sỏi", "Gravel"], "e-bike": ["Xe điện", "E-bike"], kids: ["Trẻ em", "Kids"], folding: ["Xe gấp", "Folding"],
} as const;

function categoryName(category: string, locale: Locale) {
  return categories[category as keyof typeof categories]?.[locale === "vi" ? 0 : 1] ?? category;
}

function FitPrompt({ locale, children }: { locale: Locale; children: string }) {
  return <Link to="/fit" className="fit-prompt"><strong>Tori</strong><span>{children}</span><span aria-hidden="true">↗</span>
    <span className="sr-only">{locale === "vi" ? "Tìm cỡ xe" : "Find my fit"}</span></Link>;
}

function CatalogueBike({ bike, locale, currency }: Display & { bike: BikeCard }) {
  const vi = locale === "vi";
  return <li className="card bike-card">
    <Link className="card-link" to={`/bikes/${encodeURIComponent(bike.slug)}`} viewTransition>
      <div className="bike-card-media" style={{ viewTransitionName: transitionName(bike.slug) }}>
        <Poster path={bike.poster_path ?? undefined} name="" locale={locale} />
      </div>
      <span className="eyebrow">{categoryName(bike.category, locale)}</span>
      <h2>{bike.name}</h2>
    </Link>
    <strong>{shopPrice(bike.from_price_vnd, bike.from_price_usd_minor, { locale, currency })}</strong>
    <small>{messages[locale].stock(bike.available)}</small>
    <div className="card-actions">
      <Link to={`/compare?bike=${encodeURIComponent(bike.slug)}`}>{vi ? "So sánh" : "Compare"}</Link>
    </div>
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
  const filtersLabel = vi ? "Bộ lọc" : "Filters";
  const activeCount = Number(Boolean(category)) + Number(Boolean(size.trim())) + Number(Boolean(price)) + Number(inStock);
  const categoryButtons = <div className="toolbar" role="group" aria-label={vi ? "Loại xe" : "Bike category"}>
    {["", ...Object.keys(categories)].map((key) => <Button variant="outline" key={key} aria-pressed={category === key}
      onClick={() => setParams(key ? { category: key } : {})}>
      {key ? categoryName(key, locale) : vi ? "Tất cả" : "All bikes"}
    </Button>)}
  </div>;
  const filterFields = <div className="catalogue-filter-fields">
    <label>{vi ? "Cỡ xe" : "Size"} <Input value={size} maxLength={30} onChange={(event) => setSize(event.target.value)} /></label>
    <label>{vi ? "Giá tối đa (VND)" : "Maximum price (VND)"} <Input value={price} inputMode="numeric" maxLength={15} onChange={(event) => setPrice(event.target.value.replace(/\D/g, ""))} /></label>
    <label><input type="checkbox" checked={inStock} onChange={(event) => setInStock(event.target.checked)} /> {vi ? "Còn hàng" : "In stock"}</label>
  </div>;
  return <>
    <h1 className="page-title">{vi ? "Khám phá xe đạp." : "Shop bikes."}</h1>
    <div className="catalogue-desktop-filters">
      {categoryButtons}
      {filterFields}
    </div>
    <div className="catalogue-mobile-filters">
      <Sheet>
        <SheetTrigger render={<Button variant="outline" />}>
          {filtersLabel}{activeCount > 0 && ` (${activeCount})`}
        </SheetTrigger>
        <SheetContent side="bottom" className="catalogue-filter-sheet">
          <SheetHeader><SheetTitle>{filtersLabel}</SheetTitle></SheetHeader>
          {categoryButtons}
          {filterFields}
          <SheetFooter><SheetClose render={<Button />}>{vi ? "Xem xe" : "Show bikes"}</SheetClose></SheetFooter>
        </SheetContent>
      </Sheet>
    </div>
    {result.status !== "ready" ? <p role="status">{copy[result.status]}</p>
      : result.data.length ? <ul className="cards catalogue">
        {result.data.map((bike) => <CatalogueBike key={bike.slug} bike={bike} locale={locale} currency={currency} />)}
      </ul> : <p>{copy.empty}</p>}
    {currency === "USD" && result.status === "ready" && <RateCredit locale={locale} rate={result.data[0]?.usd_rate} />}
    <FitPrompt locale={locale}>{vi ? "Bạn cần giúp chọn cỡ xe?" : "Need help choosing which size to filter for?"}</FitPrompt>
  </>;
}

const transitionName = (slug: string) => "bike-" + encodeURIComponent(slug).replace(/%/g, "_");

function BikePage({ locale, currency }: Display) {
  const { slug = "" } = useParams();
  const copy = messages[locale];
  const vi = locale === "vi";
  const result = useResource(useCallback((signal) => getBike(slug, locale, signal), [slug, locale]));
  const [sku, setSku] = useState("");
  if (result.status !== "ready") return <p role="status">{copy[result.status]}</p>;
  const bike = result.data;
  const variant = bike.variants.find((item) => item.sku === sku) ?? bike.variants.find((item) => item.available > 0) ?? bike.variants[0];
  const media = variant?.media ?? cataloguePhotos(bike, variant?.finish);
  return <>
    <Link className="back-link" to="/bikes">← {copy.bikes}</Link>
    <article className="detail">
      <PartViewer key={`${variant?.sku ?? bike.slug}:${media?.id ?? "photos"}`} path={variant ? `/products/${encodeURIComponent(bike.slug)}/parts?sku=${encodeURIComponent(variant.sku)}` : null} media={media} name={bike.name} locale={locale} transitionName={transitionName(slug)} />
      <div className="buy-panel">
        <div className="eyebrow">{categoryName(bike.category, locale)}{bike.demo && ` · ${copy.demo}`}</div>
        <h1>{bike.name}</h1>
        <p>{bike.description}</p>
        {media && !variant?.media && variant?.finish && <CataloguePhotoNotice locale={locale} />}
        {variant && <>
          <p className="price">{shopPrice(variant.price_vnd, variant.price_usd_minor, { locale, currency })}</p>
          {currency === "USD" && <RateCredit locale={locale} rate={bike.usd_rate} />}
          <fieldset className="variants">
            <legend>{vi ? "Cỡ và màu" : "Size and finish"}</legend>
            <div className="toolbar">{bike.variants.map((choice) => <Button variant="outline" key={choice.sku}
              aria-pressed={variant.sku === choice.sku} onClick={() => setSku(choice.sku)}>
              {[choice.size, choice.finish === "standard" ? null : choice.finish].filter(Boolean).join(" · ") || choice.sku}
            </Button>)}</div>
          </fieldset>
          <p role="status">{copy.stock(variant.available)}</p>
          {variant.purchasable && <AddToCart key={variant.sku} sku={variant.sku} locale={locale} />}
          <Link to={`/stores?${new URLSearchParams({ sku: variant.sku })}`}>{vi ? "Xem tồn kho theo cửa hàng" : "Check stock by store"}</Link>
        </>}
        <FitPrompt locale={locale}>{vi ? "Bạn cần giúp chọn cỡ xe?" : "Need help choosing a size?"}</FitPrompt>
      </div>
    </article>
    <ProductQuestions key={`${locale}:${bike.slug}`} locale={locale} slug={bike.slug} name={bike.name} />
    <ProductReviews key={slug} slug={slug} locale={locale} />
  </>;
}

function specValue(value: unknown, locale: Locale): string | undefined {
  if (typeof value === "string") return value.trim() || undefined;
  if (typeof value === "number") return new Intl.NumberFormat(locale === "vi" ? "vi-VN" : "en-US").format(value);
  if (typeof value === "boolean") return value ? (locale === "vi" ? "Có" : "Yes") : (locale === "vi" ? "Không" : "No");
  if (Array.isArray(value) && value.length) {
    const members = value.map((item) => specValue(item, locale));
    if (members.every((item) => item !== undefined)) return members.join(", ");
  }
}

function Comparison({ locale, currency }: Display) {
  const vi = locale === "vi";
  const copy = messages[locale];
  const [params, setParams] = useSearchParams();
  const slugs = [...new Set(params.getAll("bike").filter(Boolean))].slice(0, 3);
  const selection = JSON.stringify(slugs);
  const catalogue = useResource(useCallback((signal) => getBikes(locale, signal), [locale]));
  const details = useResource(useCallback(async (signal) => {
    const requested = JSON.parse(selection) as string[];
    return Promise.all(requested.map(async (slug) => {
      try {
        return { slug, bike: await getBike(slug, locale, signal) };
      } catch {
        return { slug, bike: undefined };
      }
    }));
  }, [selection, locale]));
  const title = vi ? "So sánh xe đạp." : "Compare bikes.";
  const unknown = vi ? "Chưa rõ" : "Unknown";
  const columns = details.status === "ready" ? details.data : [];
  const facts = [...new Set(columns.flatMap(({ bike }) => Object.keys(bike?.specs ?? {})))].sort();
  const rows: { label: string; value: (bike: BikeDetail) => string | undefined }[] = [
    { label: vi ? "Loại xe" : "Category", value: (bike) => categoryName(bike.category, locale) },
    { label: vi ? "Giá từ" : "Price from", value: ({ variants }) => {
      const cheapest = variants.reduce<BikeDetail["variants"][number] | undefined>(
        (lowest, variant) => variant.price_vnd !== null &&
          (lowest?.price_vnd == null || variant.price_vnd < lowest.price_vnd) ? variant : lowest, undefined,
      );
      return cheapest && shopPrice(cheapest.price_vnd, cheapest.price_usd_minor, { locale, currency });
    } },
    { label: vi ? "Cỡ xe" : "Sizes", value: ({ variants }) => [...new Set(variants.map(({ size }) => size))].join(", ") || undefined },
    { label: vi ? "Tồn kho" : "Stock", value: ({ variants }) => variants.length
      ? copy.stock(variants.reduce((total, variant) => total + variant.available, 0)) : undefined },
    ...facts.map((label) => ({ label, value: (bike: BikeDetail) => specValue(bike.specs[label], locale) })),
  ];
  function update(index: number, slug: string) {
    const next = [...slugs];
    next[index] = slug;
    setParams({ bike: next.filter(Boolean) });
  }
  return <>
    <h1>{title}</h1>
    <p>{vi ? "Chọn tối đa ba xe để đối chiếu giá, cỡ và thông số." : "Choose up to three bikes to compare price, sizes and specifications."}</p>
    {catalogue.status === "ready" ? <div className="compare-selectors">
      {Array.from({ length: 3 }, (_, index) => <label key={index}>
        {vi ? `Xe ${index + 1}` : `Bike ${index + 1}`}
        <NativeSelect className="w-full" value={slugs[index] ?? ""} onChange={(event) => update(index, event.target.value)}>
          <NativeSelectOption value="">{vi ? "Chọn xe" : "Choose a bike"}</NativeSelectOption>
          {slugs[index] && !catalogue.data.some(({ slug }) => slug === slugs[index])
            && <NativeSelectOption value={slugs[index]}>{vi ? "Xe không có sẵn" : "Bike unavailable"}</NativeSelectOption>}
          {catalogue.data.map(({ slug, name }) =>
            <NativeSelectOption key={slug} value={slug} disabled={slug !== slugs[index] && slugs.includes(slug)}>{name}</NativeSelectOption>)}
        </NativeSelect>
      </label>)}
    </div> : <p role="status">{copy[catalogue.status]}</p>}
    {slugs.length > 0 && details.status === "loading" && <p role="status">{copy.loading}</p>}
    {!!columns.length && <div className="comparison" tabIndex={0} role="region" aria-label={title}>
      <table>
        <thead><tr><th scope="col">{vi ? "Thông tin" : "Details"}</th>
          {columns.map(({ slug, bike }) => <th scope="col" key={slug}>
            {bike ? <Link className="card-link" to={`/bikes/${encodeURIComponent(slug)}`}>
              <Poster path={(bike.media ?? cataloguePhotos(bike))?.poster_path} name="" locale={locale} />{bike.name}
            </Link> : (vi ? "Xe không có sẵn" : "Bike unavailable")}
          </th>)}
        </tr></thead>
        <tbody>{rows.map(({ label, value }, index) => <tr key={index}>
          <th scope="row">{label}</th>
          {columns.map(({ slug, bike }) => <td key={slug}>{(bike && value(bike)) ?? unknown}</td>)}
        </tr>)}</tbody>
      </table>
    </div>}
    {currency === "USD" && <RateCredit locale={locale} rate={columns.find(({ bike }) => bike?.usd_rate)?.bike?.usd_rate} />}
  </>;
}

function App() {
  const admin = useMatch("/admin/*");

  const [locale, setLocale] = useState<Locale>(
    () => localStorage.getItem("tori-locale") === "en" ? "en" : "vi",
  );
  const { dark, setDark } = useTheme(!!admin);
  const currency = locale === "vi" ? "VND" : "USD";
  const copy = messages[locale];
  const [menuOpen, setMenuOpen] = useState(false);
  const { pathname } = useLocation();
  const navigation = useNavigationType();

  // A link opens the next page at its top; Back and Forward keep the browser's own position.
  useLayoutEffect(() => {
    if (navigation !== "POP") window.scrollTo({ top: 0, behavior: "instant" });
  }, [pathname, navigation]);

  useEffect(() => {
    document.documentElement.lang = locale;
    localStorage.setItem("tori-locale", locale);
  }, [locale]);
  if (admin) return <Admin locale={locale} dark={dark} setDark={setDark} />;

  return (
    <>
      <a className="skip-link" href="#main">{locale === "vi" ? "Tới nội dung" : "Skip to content"}</a>
      <header className="site-header">
        <BrandLink to="/" />
        <ShopMenu locale={locale} />
        <div className="settings">
          <label className="language">
            <span aria-hidden="true">{locale.toUpperCase()}</span>
            <NativeSelect aria-label={copy.language} value={locale} onChange={(event) => setLocale(event.target.value === "en" ? "en" : "vi")}>
              <NativeSelectOption value="vi">Tiếng Việt · VND</NativeSelectOption>
              <NativeSelectOption value="en">English · USD</NativeSelectOption>
            </NativeSelect>
          </label>
          <label className="theme">
            <Switch aria-label={copy.dark} checked={dark} onCheckedChange={setDark} />
            <span className="sr-only">{copy.dark}</span>
          </label>
          <ChatButton locale={locale} />
          <NavLink to="/account">{locale === "vi" ? "Tài khoản" : "Account"}</NavLink>
          <CartTray locale={locale} currency={currency} />
          <div className="phone-menu">
            <Menu.Root open={menuOpen} onOpenChange={setMenuOpen}>
              <Menu.Trigger aria-label={locale === "vi" ? "Mở menu" : "Open menu"}>
                <svg viewBox="0 0 24 24" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" aria-hidden="true"><path d="M3 8h18M3 16h18" /></svg>
              </Menu.Trigger>
              <Menu.Portal>
                <Menu.Positioner className="phone-menu-place">
                  <Menu.Popup className="phone-menu-popup">
                    {entries.map(([path, name]) => <Menu.LinkItem key={path} closeOnClick render={<Link to={"/" + path} />}>{name[locale]}</Menu.LinkItem>)}
                    {/* Keyboard and screen-reader users close the menu with Escape. */}
                    <button type="button" tabIndex={-1} onClick={() => setMenuOpen(false)}>{locale === "vi" ? "Đóng" : "Close"}</button>
                  </Menu.Popup>
                </Menu.Positioner>
              </Menu.Portal>
            </Menu.Root>
          </div>
        </div>
      </header>
      <main id="main" tabIndex={-1}>
        <Routes>
          <Route index element={<Home locale={locale} currency={currency} />} />
          <Route path="/bench" element={<RideBench locale={locale} />} />
          <Route path="/bikes" element={<Catalogue locale={locale} currency={currency} />} />
          <Route path="/bikes/:slug" element={<BikePage locale={locale} currency={currency} />} />
          <Route path="/compare" element={<Comparison locale={locale} currency={currency} />} />
          <Route path="/fit" element={<FitFinder locale={locale} />} />
          <Route path="/account/*" element={<Account locale={locale} />} />
          <Route path="/assistant" element={<Assistant key={locale} locale={locale} />} />
          <Route path="/support" element={<Support locale={locale} />} />
          <Route path="/workshop" element={<Workshop locale={locale} />} />
          <Route path="/workshop/bookings/:id" element={<WorkshopBooking locale={locale} />} />
          {gearEntries.map(([path, name]) => <Route key={path} path={path} element={<GearCatalogue key={path} section={path} title={name[locale]} locale={locale} currency={currency} />} />)}
          <Route path="/gear/:slug" element={<GearPage locale={locale} currency={currency} />} />
          <Route path="/cart" element={<CartPage locale={locale} currency={currency} />} />
          <Route path="/checkout" element={<CheckoutPage locale={locale} dark={dark} confirmation={cardConfirmation} />} />
          <Route path="/orders/:orderId/result" element={<CustomerOrder locale={locale} result />} />
          <Route path="/orders/:orderId" element={<CustomerOrder locale={locale} />} />
          <Route path="/stores" element={<Stores locale={locale} />} />
          <Route path="/journal" element={<JournalList locale={locale} />} />
          <Route path="/journal/:slug" element={<JournalArticle locale={locale} />} />
          <Route path="/launch" element={<Launch locale={locale} />} />
          <Route path="/me/bikes" element={<Bikes locale={locale} />} />
          <Route path="/orders/:orderId/handover" element={<Bikes locale={locale} />} />
          <Route path="*" element={<h1>{copy.unknown}</h1>} />
        </Routes>
      </main>
      <SiteFooter locale={locale} />
    </>
  );
}

const root = document.getElementById("root");
if (!root) throw new Error("Missing app root");

createRoot(root).render(
  <StrictMode>
    <BrowserRouter><CartProvider><App /></CartProvider></BrowserRouter>
  </StrictMode>,
);
