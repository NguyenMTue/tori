import { getBike } from "./api";
import type { Locale } from "./api";

export type Mount = "bell" | "lamp" | "bottle";
export type FitState = "fits" | "conflict" | "unknown";
type Localized = Record<Locale, string>;

export interface BenchItem {
  id: string;
  mount: Mount;
  name: Localized;
  price: number;
  fit: { state: FitState; reason: Localized };
}

interface BenchOffer {
  demo: boolean;
  bikePrice: number;
  items: readonly BenchItem[];
}

export const demoBench: BenchOffer = {
  demo: true,
  bikePrice: 6_500_000,
  items: [
    { id: "bell", mount: "bell", name: { vi: "Chuông đồng", en: "Brass bell" }, price: 240_000,
      fit: { state: "fits", reason: { vi: "Kẹp chuông vừa đoạn ghi đông 22,2 mm.", en: "The bell fits the 22.2 mm handlebar clamp zone." } } },
    { id: "lamp", mount: "lamp", name: { vi: "Đèn trước", en: "Front light" }, price: 490_000,
      fit: { state: "fits", reason: { vi: "Ngàm đèn vừa đoạn ghi đông 25,4 mm.", en: "The light bracket fits the 25.4 mm handlebar section." } } },
    { id: "bottle", mount: "bottle", name: { vi: "Bình và gọng", en: "Bottle and cage" }, price: 350_000,
      fit: { state: "fits", reason: { vi: "Mô hình đặt gọng trên hai điểm cách nhau 64 mm. Cần đo xe thật để xác nhận.", en: "The model places the cage on two bosses 64 mm apart. Measure the actual bike to confirm." } } },
    { id: "wide-bell", mount: "bell", name: { vi: "Chuông kẹp 31,8 mm", en: "31.8 mm bell" }, price: 260_000,
      fit: { state: "conflict", reason: { vi: "Kẹp rộng 31,8 mm, vị trí lắp chỉ 22,2 mm.", en: "The clamp is 31.8 mm and the mount is 22.2 mm." } } },
    { id: "quick-light", mount: "lamp", name: { vi: "Đèn ngàm nhanh", en: "Quick-mount light" }, price: 520_000,
      fit: { state: "unknown", reason: { vi: "Chưa có số đo của ngàm đèn.", en: "The light bracket measurement is missing." } } },
  ],
};

export async function getBench(locale: Locale, signal: AbortSignal): Promise<BenchOffer> {
  // Published hardware-fit decisions will replace the sample offer as a unit.
  const bike = await getBike("demo-city", locale, signal);
  const prices = bike.variants.flatMap(({ available, price_vnd }) =>
    available > 0 && price_vnd !== null ? [price_vnd] : [],
  );
  const price = Math.min(...prices);
  return Number.isFinite(price) ? { ...demoBench, bikePrice: price } : demoBench;
}
