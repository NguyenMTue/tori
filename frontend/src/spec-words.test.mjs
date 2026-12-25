import { readFileSync } from "node:fs";
import { expect, test } from "vitest";

import { bikeParts, namedSpecs, specValue } from "./bike-facts";
import { specName } from "./spec-words";

const vietnamese = /[ăâđêôơưàáảãạằắẳẵặầấẩẫậèéẻẽẹềếểễệìíỉĩịòóỏõọồốổỗộờớởỡợùúủũụừứửữựỳýỷỹỵ]/i;
const bikes = JSON.parse(readFileSync(new URL("../../backend/data/catalogue-real.json", import.meta.url), "utf8")).filter(({ department }) => department === "bikes");

test("an English page names and describes no part in Vietnamese", () => {
  expect(bikes.length).toBeGreaterThan(20);
  const left = bikes.flatMap(({ name, specs }) => Object.entries(specs ?? {})
    .flatMap(([key, value]) => [specName(key, "en"), specValue(value, "en") ?? ""]).filter((text) => vietnamese.test(text) || /\bvan\b|[a-z]_[a-z]/.test(text)).map((text) => `${name}: ${text}`));
  expect(left).toEqual([]);
});

test("every part of a bike has its own name in both languages", () => {
  const unknown = new Set(bikes.flatMap(({ specs }) => Object.keys(specs ?? {})).filter((key) => /[A-Z]/.test(key) && specName(key, "vi") === specName(key, "en")));
  expect([...unknown]).toEqual([]);
  expect(specName("Yên/Saddle", "vi")).toBe("Yên");
  expect(specName("Yên/Saddle", "en")).toBe("Saddle");
  expect(specName("Something new", "vi")).toBe("Something new");
});

test("the short list of parts still finds them under the maker's own names", () => {
  const trek = bikes.find(({ name }) => name.includes("Marlin 6"));
  const value = (label, locale) => bikeParts.find((part) => part.label.en === label).value(trek.specs, locale);
  expect(value("Brakes", "en")).toBe("Shimano MT200 hydraulic disc.");
  expect(value("Brakes", "vi")).toBe("Đĩa thủy lực Shimano MT200.");
});

test("two lines of one part keep both values", () => {
  expect([...namedSpecs({ Khung: "A", Frame: "B", Notes: "" }, "vi")]).toEqual([["Khung", "A, B"]]);
});
