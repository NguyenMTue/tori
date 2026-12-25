import { expect, test } from "vitest";
import { readPrice } from "./typed-numbers";

test.each([
  ["", ""], ["30000000", "30000000"], ["30.000.000", "30000000"], ["30,000,000 đ", "30000000"], ["30 000 000", "30000000"],
  ["30tr", "30000000"], ["30 triệu", "30000000"], ["30 TRIỆU đồng", "30000000"], ["30 million", "30000000"], ["1,5tr", "1500000"], ["2.25 triệu", "2250000"],
  ["500k", "500000"], ["$1,200", "1200"],
  ["30t", undefined], ["30.0", undefined], ["1.000,5", undefined], ["1,5", undefined], ["abc", undefined], ["tr", undefined], ["-5", undefined], ["999999999999tr", undefined],
])("the price %j reads as %j", (typed, price) => expect(readPrice(typed)).toBe(price));
