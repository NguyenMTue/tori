import type { Locale } from "./api";

const held = { vi: "Chưa xác nhận đã hoàn tiền — cửa hàng đang kiểm tra", en: "Refund not confirmed — the store is checking it" };
const labels: Record<string, { vi: string; en: string }> = {
  due: { vi: "Chờ hoàn tiền — chưa hoàn", en: "Refund due — not yet refunded" },
  cash_due: { vi: "Chờ trả lại tiền mặt — chưa hoàn", en: "Cash refund due — not yet refunded" },
  checking: { vi: "Đang xác minh hoàn tiền", en: "Verifying refund — not yet confirmed" },
  blocked: held,
  needs_review: held,
  succeeded: { vi: "Đã hoàn tiền", en: "Refunded" },
};

export function refundStatus(status: string, locale: Locale) {
  return labels[status]?.[locale] ?? status;
}
