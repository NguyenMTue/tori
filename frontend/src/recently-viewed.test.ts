import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  clearRecentlyViewed,
  readRecentlyViewed,
  RECENTLY_VIEWED_KEY,
  RECENTLY_VIEWED_LIMIT,
  recordRecentlyViewed,
  removeRecentlyViewed,
  resetRecentlyViewedMemory,
  toViewedProduct,
  type ViewedProduct,
} from "./recently-viewed";
import type { BikeDetail } from "./api";

function makeStorage() {
  const store = new Map<string, string>();
  return {
    getItem: (key: string) => store.get(key) ?? null,
    setItem: (key: string, value: string) => { store.set(key, value); },
    removeItem: (key: string) => { store.delete(key); },
    clear: () => { store.clear(); },
  };
}

function makeItem(slug: string, overrides: Partial<ViewedProduct> = {}): ViewedProduct {
  return {
    slug,
    kind: "bike",
    name: `Bike ${slug}`,
    names: { vi: `Xe ${slug}` },
    brand: "Giant",
    category: "city",
    category_name: "Thành phố",
    categories: { vi: "Thành phố" },
    poster_path: null,
    from_price_vnd: 10_000_000,
    from_price_usd_minor: null,
    price_converted: false,
    available: 2,
    viewed_at: 100,
    ...overrides,
  };
}

describe("recently-viewed", () => {
  const storage = makeStorage();

  beforeEach(() => {
    storage.clear();
    resetRecentlyViewedMemory();
    vi.stubGlobal("window", {
      localStorage: storage,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    });
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("records, deduplicates, merges bilingual fields, and keeps newest first", () => {
    recordRecentlyViewed(makeItem("a", { viewed_at: 1 }));
    recordRecentlyViewed(makeItem("b", { viewed_at: 2 }));
    recordRecentlyViewed(
      makeItem("a", {
        name: "Bike A EN",
        names: { en: "Bike A EN" },
        category_name: "City",
        categories: { en: "City" },
        from_price_usd_minor: 40_000,
        viewed_at: 3,
      }),
    );

    const items = readRecentlyViewed();
    expect(items.map((item) => item.slug)).toEqual(["a", "b"]);
    expect(items[0].names).toEqual({ vi: "Xe a", en: "Bike A EN" });
    expect(items[0].categories).toEqual({ vi: "Thành phố", en: "City" });
    expect(items[0].from_price_usd_minor).toBe(40_000);
  });

  it("caps stored items at RECENTLY_VIEWED_LIMIT", () => {
    for (let i = 0; i < RECENTLY_VIEWED_LIMIT + 3; i += 1) {
      recordRecentlyViewed(makeItem(`slug-${i}`, { viewed_at: i }));
    }
    const items = readRecentlyViewed();
    expect(items).toHaveLength(RECENTLY_VIEWED_LIMIT);
    expect(items[0].slug).toBe(`slug-${RECENTLY_VIEWED_LIMIT + 2}`);
  });

  it("removes a single item and clears all items", () => {
    recordRecentlyViewed(makeItem("a"));
    recordRecentlyViewed(makeItem("b"));
    removeRecentlyViewed("a");
    expect(readRecentlyViewed().map((item) => item.slug)).toEqual(["b"]);
    clearRecentlyViewed();
    expect(readRecentlyViewed()).toEqual([]);
  });

  it("ignores corrupt JSON and invalid entries", () => {
    storage.setItem(RECENTLY_VIEWED_KEY, "{not-json");
    expect(readRecentlyViewed()).toEqual([]);
    storage.setItem(
      RECENTLY_VIEWED_KEY,
      JSON.stringify([
        null,
        { slug: "", kind: "bike", name: "Bad", category: "city" },
        { slug: "ok", kind: "unknown", name: "Bad", category: "city" },
        makeItem("valid"),
      ]),
    );
    expect(readRecentlyViewed().map((item) => item.slug)).toEqual(["valid"]);
  });

  it("falls back safely in memory when localStorage throws", () => {
    vi.stubGlobal("window", {
      localStorage: {
        getItem: () => { throw new Error("SecurityError"); },
        setItem: () => { throw new Error("QuotaExceededError"); },
        removeItem: () => { throw new Error("SecurityError"); },
      },
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    });
    expect(readRecentlyViewed()).toEqual([]);
    recordRecentlyViewed(makeItem("mem-1"));
    expect(readRecentlyViewed().map((item) => item.slug)).toEqual(["mem-1"]);
    removeRecentlyViewed("mem-1");
    expect(readRecentlyViewed()).toEqual([]);
    recordRecentlyViewed(makeItem("mem-2"));
    clearRecentlyViewed();
    expect(readRecentlyViewed()).toEqual([]);
  });

  it("converts BikeDetail into a viewed record picking the cheapest variant price", () => {
    const detail: BikeDetail = {
      provenance: { brand: "Trek", price: { converted: true } },
      slug: "trek-fx-2",
      name: "Trek FX 2",
      description: "",
      category: "city",
      category_name: "City",
      specs: {},
      media: null,
      demo: false,
      usd_rate: null,
      variants: [
        { sku: "1", options: {}, size: "L", finish: null, paint_hex: null, media: null, price_vnd: 15_000_000, purchasable: true, price_usd_minor: 60000, available: 2, pickup_only: false },
        { sku: "2", options: {}, size: "M", finish: null, paint_hex: null, media: null, price_vnd: 12_000_000, purchasable: false, price_usd_minor: 48000, available: 0, pickup_only: false },
      ],
    };
    const viewed = toViewedProduct(detail, "bike", "en", "/cutouts/trek-fx-2.webp");
    expect(viewed.from_price_vnd).toBe(12_000_000);
    expect(viewed.from_price_usd_minor).toBe(48000);
    expect(viewed.price_converted).toBe(true);
    expect(viewed.available).toBe(2);
    expect(viewed.names).toEqual({ en: "Trek FX 2" });
  });
});
