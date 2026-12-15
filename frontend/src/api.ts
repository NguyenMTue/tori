export type Locale = "vi" | "en";
export type Currency = "VND" | "USD";

export interface BikeCard {
  slug: string;
  category: string;
  name: string;
  demo: boolean;
  from_price_vnd: number;
  available: number;
}

export interface BikeDetail {
  slug: string;
  name: string;
  description: string;
  demo: boolean;
  variants: {
    sku: string;
    size: string;
    finish: string;
    price_vnd: number;
    available: number;
  }[];
}

async function request<T>(path: string, locale: Locale, signal: AbortSignal): Promise<T> {
  const query = new URLSearchParams({ locale });
  const response = await fetch(`/api${path}?${query}`, {
    credentials: "same-origin",
    headers: { Accept: "application/json" },
    signal,
  });
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return response.json() as Promise<T>;
}

export const getBikes = (locale: Locale, signal: AbortSignal) =>
  request<BikeCard[]>("/bikes", locale, signal);

export const getBike = (slug: string, locale: Locale, signal: AbortSignal) =>
  request<BikeDetail>(`/bikes/${encodeURIComponent(slug)}`, locale, signal);

export function formatPrice(minorUnits: number, locale: Locale, currency: Currency) {
  const units = currency === "USD" ? minorUnits / 100 : minorUnits;
  return new Intl.NumberFormat(locale === "vi" ? "vi-VN" : "en-US", {
    style: "currency",
    currency,
  }).format(units);
}
