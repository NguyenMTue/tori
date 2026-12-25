import { useEffect } from "react";
import type { Locale } from "./api";
import { entries } from "./shop-menu";

const names: Record<string, Record<Locale, string>> = {
  ...Object.fromEntries(entries),
  admin: { vi: "Quản trị", en: "Admin" },
  assistant: { vi: "Hỏi Tori", en: "Ask Tori" },
  bench: { vi: "Bàn thử phụ kiện", en: "Accessory bench" },
  cart: { vi: "Giỏ hàng", en: "Cart" },
  checkout: { vi: "Thanh toán", en: "Checkout" },
  compare: { vi: "So sánh xe đạp", en: "Compare bikes" },
  fit: { vi: "Tìm cỡ xe", en: "Find my fit" },
  gear: { vi: "Sản phẩm", en: "Product" },
  journal: { vi: "Nhật ký", en: "Journal" },
  me: { vi: "Xe của tôi", en: "My bikes" },
  orders: { vi: "Đơn hàng", en: "Order" },
  privacy: { vi: "Quyền riêng tư", en: "Privacy" },
  returns: { vi: "Đổi trả", en: "Returns" },
  shipping: { vi: "Giao hàng", en: "Shipping" },
  support: { vi: "Hỗ trợ", en: "Support" },
  terms: { vi: "Điều khoản", en: "Terms" },
  "test-ride": { vi: "Đặt lịch thử xe", en: "Book a test ride" },
};

/** The name of the page an address opens, from its first part; the home page and unknown ones have none. */
export const pathTitle = (pathname: string, locale: Locale) => names[pathname.split("/")[1]]?.[locale];
export const tabTitle = (name?: string) => name ? `${name} | Tori` : "Tori";

/** Names the tab after what a page has loaded, over the title of its address. */
export function usePageTitle(name?: string) {
  useEffect(() => { if (name) document.title = tabTitle(name); }, [name]);
}
