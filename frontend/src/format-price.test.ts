import { fc, test } from "@fast-check/vitest";
import { expect } from "vitest";

import { formatPrice } from "./api";

test.prop([fc.nat(10_000_000_000), fc.constantFrom("vi" as const, "en" as const)], { seed: 1224 })(
  "a formatted price keeps every digit of the amount",
  (amount, locale) => {
    expect(formatPrice(amount, locale, "VND").replace(/\D/g, "")).toBe(String(amount));
    expect(formatPrice(amount, locale, "USD").replace(/\D/g, "")).toBe(String(amount).padStart(3, "0"));
  },
);
