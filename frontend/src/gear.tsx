import { useEffect, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router";

import { formatPrice, getGear, getGearDetail } from "./api";
import type { Currency, GearCard, GearDetail, GearKind, Locale } from "./api";
import { Button } from "./components/ui/button";
import { Input } from "./components/ui/input";
import { NativeSelect, NativeSelectOption } from "./components/ui/native-select";
import { cataloguePhotos, CataloguePhotoNotice, Poster, Viewer } from "./media";
import { gearEntries } from "./shop-menu";
import { ProductQuestions } from "./assistant";
import { AddToCart, PickupOnly } from "./cart";
import { RateCredit } from "./rate-credit";

const sections = {
  "riding-gear": ["accessory", "helmet", "wear", "electronics"],
  "parts-tools": ["part", "tool"],
} satisfies Record<string, GearKind[]>;

const names = {
  accessory: { vi: "Phụ kiện", en: "Accessories" },
  helmet: { vi: "Mũ bảo hiểm", en: "Helmets" },
  wear: { vi: "Trang phục", en: "Apparel" },
  electronics: { vi: "Thiết bị điện tử", en: "Electronics" },
  part: { vi: "Phụ tùng", en: "Parts" },
  tool: { vi: "Dụng cụ", en: "Tools" },
};

const copy = {
  vi: { loading: "Đang tải…", error: "Không thể tải sản phẩm. Chưa xác nhận được tồn kho.", missing: "Không tìm thấy sản phẩm.", empty: "Không có sản phẩm phù hợp.", all: "Tất cả", kind: "Loại sản phẩm", filter: "Chỉ hiện hàng có sẵn", soldOut: "Hết hàng", stock: (count: number) => `Còn ${count} sản phẩm`, variants: "Phiên bản", noVariants: "Chưa có phiên bản để chọn.", from: "Từ", priceUnknown: "Giá chưa xác minh", usdUnknown: "Chưa có giá USD." },
  en: { loading: "Loading…", error: "Could not load products. Stock is unconfirmed.", missing: "Product not found.", empty: "No matching products.", all: "All", kind: "Product type", filter: "In stock only", soldOut: "Out of stock", stock: (count: number) => `${count} in stock`, variants: "Options", noVariants: "No options available.", from: "From", priceUnknown: "Price unverified", usdUnknown: "USD pricing is unavailable." },
};

type Display = { locale: Locale; currency: Currency };

function price(vnd: number | null, usd: number | null, { locale, currency }: Display) {
  const amount = currency === "VND" ? vnd : usd;
  return amount === null ? (vnd === null ? copy[locale].priceUnknown : copy[locale].usdUnknown) : formatPrice(amount, locale, currency);
}

export function GearCatalogue({ section, title, locale, currency }: Display & { section: keyof typeof sections; title: string }) {
  const [search, setSearch] = useSearchParams();
  const kinds = sections[section];
  const selected = kinds.find((kind) => kind === search.get("kind"));
  const inStock = search.get("in_stock") === "true";
  const size = (search.get("size") ?? "").trim().slice(0, 30);
  const maxPrice = (search.get("max_price_vnd") ?? "").replace(/\D/g, "").slice(0, 15);
  const [result, setResult] = useState<{ key: string; items: GearCard[] | null }>();
  const key = JSON.stringify([section, selected, inStock, locale, size, maxPrice]);
  const text = copy[locale];

  useEffect(() => {
    const controller = new AbortController();
    const filters = {
      ...(inStock ? { in_stock: "true" } : {}),
      ...(size ? { size } : {}),
      ...(maxPrice ? { max_price_vnd: maxPrice } : {}),
    };
    void Promise.all((selected ? [selected] : kinds).map((kind) => getGear(kind, locale, controller.signal, filters)))
      .then((groups) => {
        if (!controller.signal.aborted) setResult({ key, items: groups.flat() });
      }, () => {
        if (!controller.signal.aborted) setResult({ key, items: null });
      });
    return () => controller.abort();
  }, [key, kinds, selected, inStock, locale, size, maxPrice]);

  function filter(name: string, value: string) {
    setSearch((current) => {
      const next = new URLSearchParams(current);
      if (value) next.set(name, value);
      else next.delete(name);
      return next;
    }, { replace: true });
  }

  const items = result?.key === key ? result.items : undefined;
  return <>
    <h1>{title}</h1>
    <div className="catalogue-filter-fields">
      <label>{text.kind} <NativeSelect value={selected ?? ""} onChange={(event) => filter("kind", event.target.value)}>
        <NativeSelectOption value="">{text.all}</NativeSelectOption>
        {kinds.map((kind) => <NativeSelectOption key={kind} value={kind}>{names[kind][locale]}</NativeSelectOption>)}
      </NativeSelect></label>
      <label>{locale === "vi" ? "Cỡ" : "Size"} <Input value={search.get("size")?.slice(0, 30) ?? ""} maxLength={30} onChange={(event) => filter("size", event.target.value)} /></label>
      <label>{locale === "vi" ? "Giá tối đa (VND)" : "Maximum price (VND)"} <Input value={maxPrice} inputMode="numeric" maxLength={15} onChange={(event) => filter("max_price_vnd", event.target.value.replace(/\D/g, ""))} /></label>
      <label><input type="checkbox" checked={inStock} onChange={(event) => filter("in_stock", event.target.checked ? "true" : "")} /> {text.filter}</label>
    </div>
    {!items?.length && <p role="status">{items === undefined ? text.loading : items === null ? text.error : text.empty}</p>}
    {!!items?.length && <ul className="catalogue cards" aria-label={title}>
      {items.map((item) => <li className="card" key={item.slug}>
        <Link className="card-link" to={`/gear/${item.slug}`}>
          {item.poster_path && <Poster path={item.poster_path} name="" locale={locale} />}
          <span className="eyebrow">{names[item.kind][locale]}</span>
          <h2>{item.name}</h2>
          <p>{(currency === "VND" ? item.from_price_vnd : item.from_price_usd_minor) !== null && `${text.from} `}
            {price(item.from_price_vnd, item.from_price_usd_minor, { locale, currency })}</p>
          <small>{item.available > 0 ? text.stock(item.available) : text.soldOut}</small>
        </Link>
      </li>)}
    </ul>}
    {currency === "USD" && <RateCredit locale={locale} rate={items?.[0]?.usd_rate} />}
  </>;
}

export function GearPage({ locale, currency }: Display) {
  const { slug = "" } = useParams();
  const [result, setResult] = useState<{ key: string; product: GearDetail | "missing" | "error" }>();
  const [selection, setSelection] = useState<{ slug: string; sku: string }>();
  const key = `${slug}:${locale}`;
  const text = copy[locale];

  useEffect(() => {
    const controller = new AbortController();
    void getGearDetail(slug, locale, controller.signal).then((product) => {
      if (!controller.signal.aborted) setResult({ key, product });
    }, (error: unknown) => {
      if (!controller.signal.aborted) setResult({ key, product: error instanceof Response && error.status === 404 ? "missing" : "error" });
    });
    return () => controller.abort();
  }, [key, slug, locale]);

  const product = result?.key === key ? result.product : undefined;
  if (product === undefined) return <p role="status">{text.loading}</p>;
  if (product === "error") return <p role="alert">{text.error}</p>;
  if (product === "missing" || product.kind === "bike") return <h1>{text.missing}</h1>;

  const variant = (selection?.slug === slug && product.variants.find((item) => item.sku === selection.sku))
    || product.variants.find((item) => item.purchasable) || product.variants[0];
  const media = variant?.media ?? cataloguePhotos(product, variant?.finish);
  const [path, name] = product.kind === "part" || product.kind === "tool" ? gearEntries[1] : gearEntries[0];
  return <>
    <Link className="back-link" to={`/${path}`}>← {name[locale]}</Link>
    <article className="detail">
      <Viewer key={media?.id ?? variant?.sku ?? slug} media={media} name={product.name} locale={locale} gear />
      <div className="buy-panel">
        <div className="eyebrow">{names[product.kind][locale]}</div>
        <h1>{product.name}</h1>
        <p>{product.description}</p>
        {media && !variant?.media && variant?.finish && <CataloguePhotoNotice locale={locale} />}
        {variant ? <>
          <p className="price">{price(variant.price_vnd, variant.price_usd_minor, { locale, currency })}</p>
          {currency === "USD" && <RateCredit locale={locale} rate={product.usd_rate} />}
          {product.variants.length > 1 && <fieldset className="variants">
            <legend>{text.variants}</legend>
            <div className="toolbar">{product.variants.map((choice) => <Button key={choice.sku} variant="outline" aria-pressed={choice.sku === variant.sku}
              onClick={() => setSelection({ slug, sku: choice.sku })}>
              {Object.values(choice.options).join(" · ") || choice.sku}
            </Button>)}</div>
          </fieldset>}
          {product.variants.length === 1 && !!Object.keys(variant.options).length && <p>{Object.values(variant.options).join(" · ")}</p>}
          <p role="status">{variant.available > 0 ? text.stock(variant.available) : text.soldOut}</p>
          {variant.pickup_only && <PickupOnly locale={locale} />}
          {variant.purchasable && <AddToCart key={variant.sku} sku={variant.sku} locale={locale} loose />}
        </> : <p role="status">{text.noVariants}</p>}
      </div>
    </article>
    <ProductQuestions key={`${locale}:${product.slug}`} locale={locale} slug={product.slug} name={product.name} />
  </>;
}
