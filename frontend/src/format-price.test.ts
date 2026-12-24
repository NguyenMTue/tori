import { fc, test } from "@fast-check/vitest";
import { expect } from "vitest";

import { formatPrice } from "./api";
import { centsPerDong, dongBound } from "./rate-credit";

test.prop([fc.nat(10_000_000_000), fc.constantFrom("vi" as const, "en" as const)], { seed: 1224 })(
  "a formatted price keeps every digit of the amount",
  (amount, locale) => {
    expect(formatPrice(amount, locale, "VND").replace(/\D/g, "")).toBe(String(amount));
    expect(formatPrice(amount, locale, "USD").replace(/\D/g, "")).toBe(String(amount).padStart(3, "0"));
  },
);

test.prop([fc.integer({ min: 15_000, max: 40_000 }), fc.integer({ min: 1, max: 7_500 })], { seed: 1225 })(
  "a dollar bound keeps the price that shows that amount and comes back as typed",
  // Up to the dearest price here, 300 million dong at 40,000.
  (rate, dollars) => {
    const cards = [1_000_000, 300_000_000].map((vnd) => ({ from_price_vnd: vnd, from_price_usd_minor: Math.round(vnd * 100 / rate), usd_rate: { source: "x", effective_on: "2026-12-25" } }));
    const cents = centsPerDong(cards)!;
    const vnd = dollars * rate;
    expect(dongBound(dollars, cents, "from")).toBeLessThanOrEqual(vnd);
    expect(dongBound(dollars, cents, "to")).toBeGreaterThanOrEqual(vnd);
    for (const side of ["from", "to"] as const) expect(Math.round(dongBound(dollars, cents, side) * cents / 100)).toBe(dollars);
  },
);

test("without a USD rate nothing is converted", () => {
  expect(centsPerDong([{ from_price_vnd: 1_000_000, from_price_usd_minor: 4000, usd_rate: null }])).toBeUndefined();
});
