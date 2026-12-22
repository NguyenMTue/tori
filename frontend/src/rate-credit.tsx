import type { Locale, UsdRate } from "./api";

export function RateCredit({ locale, rate }: { locale: Locale; rate?: UsdRate | null }) {
  if (!rate) return null;
  return <small>
    {locale === "vi" ? "Giá USD chỉ mang tính tham khảo. Xem tổng tiền khi thanh toán." : "USD prices are estimates. Check the total at checkout."}{" "}
    {rate.source === "ExchangeRate-API" ? <a href="https://www.exchangerate-api.com">Rates By Exchange Rate API</a> : rate.source}
    {" · "}<time dateTime={rate.effective_on}>{rate.effective_on}</time>
  </small>;
}
