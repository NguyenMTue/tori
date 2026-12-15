export type Locale = "vi" | "en";
export type Currency = "VND" | "USD";

export interface UsdRate {
  source: string;
  effective_on: string;
}

export interface BikeCard {
  slug: string;
  category: string;
  name: string;
  demo: boolean;
  from_price_vnd: number | null;
  from_price_usd_minor: number | null;
  usd_rate: UsdRate | null;
  available: number;
}

export interface BikeMedia {
  id?: number;
  version?: string;
  glb_path: string | null;
  poster_path: string;
  angle_paths: string[];
  reference_size: string | null;
}

export interface BikeDetail {
  slug: string;
  name: string;
  description: string;
  category: string;
  specs: Record<string, unknown>;
  media: BikeMedia | null;
  demo: boolean;
  usd_rate: UsdRate | null;
  variants: {
    sku: string;
    size: string | null;
    finish: string | null;
    paint_hex: string | null;
    media: BikeMedia | null;
    price_vnd: number | null;
    purchasable: boolean;
    price_usd_minor: number | null;
    available: number;
  }[];
}

async function request<T>(path: string, locale: Locale, signal: AbortSignal, filters?: Record<string, string>): Promise<T> {
  const query = new URLSearchParams({ ...filters, locale });
  const response = await fetch(`/api${path}?${query}`, {
    credentials: "same-origin",
    headers: { Accept: "application/json" },
    signal,
  });
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return response.json() as Promise<T>;
}

export const getBikes = (locale: Locale, signal: AbortSignal, filters?: Record<string, string>) =>
  request<BikeCard[]>("/bikes", locale, signal, { limit: "100", ...filters });

export const getBike = (slug: string, locale: Locale, signal: AbortSignal) =>
  request<BikeDetail>(`/bikes/${encodeURIComponent(slug)}`, locale, signal);

export function formatPrice(minorUnits: number, locale: Locale, currency: Currency) {
  const units = currency === "USD" ? minorUnits / 100 : minorUnits;
  return new Intl.NumberFormat(locale === "vi" ? "vi-VN" : "en-US", {
    style: "currency",
    currency,
  }).format(units);
}
