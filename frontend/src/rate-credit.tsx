import type { Locale, ProductCard, UsdRate } from "./api";

/** US cents for one dong, read from the prices the page already shows; undefined without a USD rate.
 * shortcut: a derived rate can differ from the server by a cent; use the rate itself when the API sends it. */
export function centsPerDong(cards: Pick<ProductCard, "from_price_vnd" | "from_price_usd_minor" | "usd_rate">[] = []) {
  // The dearest price carries the smallest rounding error.
  const [dearest] = cards.filter((card) => card.usd_rate && card.from_price_vnd && card.from_price_usd_minor).sort((a, b) => b.from_price_vnd! - a.from_price_vnd!);
  return dearest && dearest.from_price_usd_minor! / dearest.from_price_vnd!;
}

/** A typed dollar bound in dong; half a cent of room keeps a price that shows exactly this amount. */
export const dongBound = (dollars: number, cents: number, side: "from" | "to") =>
  Math.max(0, side === "from" ? Math.floor((dollars * 100 - .5) / cents) : Math.ceil((dollars * 100 + .5) / cents));

export function RateCredit({ locale, rate }: { locale: Locale; rate?: UsdRate | null }) {
  if (!rate) return null;
  return <small>
    {locale === "vi" ? "Giá USD chỉ mang tính tham khảo. Xem tổng tiền khi thanh toán." : "USD prices are estimates. Check the total at checkout."}{" "}
    {rate.source === "ExchangeRate-API" ? <a href="https://www.exchangerate-api.com">Rates By Exchange Rate API</a> : rate.source}
    {" · "}<time dateTime={rate.effective_on}>{rate.effective_on}</time>
  </small>;
}
