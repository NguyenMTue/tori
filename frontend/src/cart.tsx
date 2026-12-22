import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import { Link } from "react-router";
import { ShoppingBag } from "lucide-react";
import { changeCartLine, formatPrice, getCart, removeCartService, ShopApiError } from "./api";
import type { Cart, CartLine, Currency, Locale } from "./api";
import { RateCredit } from "./rate-credit";
import { Button } from "./components/ui/button";
import { Sheet, SheetClose, SheetContent, SheetDescription, SheetFooter, SheetHeader, SheetTitle, SheetTrigger } from "./components/ui/sheet";

type Display = { locale: Locale; currency: Currency };

const messages = {
  vi: {
    title: "Giỏ hàng", page: "Xem giỏ hàng", close: "Đóng", empty: "Giỏ hàng đang trống.", add: "Thêm vào giỏ", addLoose: "Thêm vào giỏ (không lắp đặt)",
    busy: "Đang cập nhật giỏ hàng…", error: "Không thể xác nhận giỏ hàng. Hãy tải lại trước khi chỉnh sửa.", retry: "Tải lại giỏ hàng", changed: "Giỏ hàng đã thay đổi. Hãy xem lại rồi thử lại.",
    stockChanged: "Tồn kho đã thay đổi. Hãy xem lại số lượng.", priceUnknown: "Giá chưa xác minh.", currencyUnknown: "Chưa có giá USD.", perUnit: "mỗi sản phẩm", noHold: "Thêm vào giỏ không giữ hàng.",
    remove: "Xóa", decrease: "Giảm số lượng", increase: "Tăng số lượng", quantity: "Số lượng", stock: (count: number) => `Còn ${count} sản phẩm`,
    added: "Đã thêm vào giỏ hàng.", services: "Dịch vụ xưởng", noStock: "Không đủ hàng cho số lượng đã chọn.", full: "Giỏ đã đủ 10 món khác nhau. Hãy đặt đơn này trước.",
  },
  en: {
    title: "Cart", page: "View cart", close: "Close", empty: "Your cart is empty.", add: "Add to cart", addLoose: "Add to cart (unfitted)",
    busy: "Updating cart…", error: "Could not confirm your cart. Refresh it before editing.", retry: "Refresh cart", changed: "Your cart changed. Review it and try again.",
    stockChanged: "Stock changed. Review your quantity.", priceUnknown: "Price unverified.", currencyUnknown: "USD pricing is unavailable.", perUnit: "per item", noHold: "Adding items to your cart does not reserve them.",
    remove: "Remove", decrease: "Decrease quantity", increase: "Increase quantity", quantity: "Quantity", stock: (count: number) => `${count} in stock`,
    added: "Added to your cart.", services: "Workshop services", noStock: "Not enough stock for the selected quantity.", full: "Your cart already holds 10 different items. Order these first.",
  },
};

type CartNotice = "error" | "changed" | "stockChanged" | "full" | "priceUnknown";

function useCartState() {
  const [cart, setCart] = useState<Cart>();
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<CartNotice>();
  const current = useRef<Cart | undefined>(undefined);
  const pending = useRef(false);
  const generation = useRef(0);

  const publish = useCallback((value?: Cart) => {
    current.current = value;
    setCart(value);
  }, []);

  const run = useCallback(async (edit?: (value: Cart) => Promise<Cart>) => {
    if (pending.current) return false;
    pending.current = true;
    const started = generation.current;
    setBusy(true);
    setNotice(undefined);
    try {
      const initial = edit ? current.current ?? await getCart() : await getCart();
      if (started !== generation.current) return false;
      const next = edit ? await edit(initial) : initial;
      if (started !== generation.current) return false;
      publish(next);
      return true;
    } catch (error) {
      if (started !== generation.current) return false;
      if (edit && error instanceof ShopApiError && error.status === 409) {
        try {
          const updated = await getCart();
          if (started !== generation.current) return false;
          publish(updated);
          setNotice(error.code === "cart_changed" ? "changed" : error.code === "stock_unavailable" ? "stockChanged" : error.code === "price_unverified" ? "priceUnknown" : error.code === "cart_full" ? "full" : "changed");
          return false;
        } catch {
          if (started !== generation.current) return false;
          publish();
        }
      } else {
        publish();
      }
      setNotice("error");
      return false;
    } finally {
      if (started === generation.current) {
        pending.current = false;
        setBusy(false);
      }
    }
  }, [publish]);

  const refresh = useCallback(() => run(), [run]);
  const invalidate = useCallback(() => {
    generation.current += 1;
    pending.current = false;
    publish();
    setNotice(undefined);
    void run();
  }, [publish, run]);
  return { cart, busy, notice, refresh, run, invalidate };
}

const CartContext = createContext<ReturnType<typeof useCartState> | null>(null);

export function CartProvider({ children }: { children: ReactNode }) {
  return <CartContext.Provider value={useCartState()}>{children}</CartContext.Provider>;
}

export function useCart() {
  const state = useContext(CartContext);
  if (!state) throw new Error("Cart provider is missing");
  return state;
}

const lineName = (line: CartLine, locale: Locale) => (locale === "vi" ? line.name_vi : line.name_en) ?? line.sku;
const inStock = (line: CartLine) => line.stock.reduce((total, store) => total + store.available, 0);

/** One sentence for each line that cannot be bought as it is now. */
export function cartProblems(cart: Cart, locale: Locale) {
  const vi = locale === "vi";
  return cart.lines.flatMap((line) => {
    const name = lineName(line, locale);
    const available = inStock(line);
    if (available === 0) return vi ? `${name} đã hết hàng.` : `${name} is sold out.`;
    if (available < line.quantity) return vi ? `${name} chỉ còn ${available}, trong giỏ có ${line.quantity}.` : `Only ${available} of ${name} left; your cart has ${line.quantity}.`;
    if (line.unit_vnd === null) return vi ? `${name} chưa có giá xác minh.` : `${name} has no verified price.`;
    return [];
  });
}

/** Said wherever an item without a usable weight is shown, before the customer picks a delivery method. */
export function PickupOnly({ locale, names }: { locale: Locale; names?: string[] }) {
  const vi = locale === "vi";
  return <p><strong>{vi ? "Chỉ nhận tại cửa hàng" : "Store pickup only"}{names && `: ${names.join(", ")}`}.</strong>{" "}
    {vi ? "Chưa có cân nặng chính thức để tính phí giao hàng." : "There is no official weight to work out a delivery fee."}</p>;
}

export const pickupOnlyNames = (cart: Cart, locale: Locale) => cart.lines.filter((line) => line.weight_grams === null).map((line) => lineName(line, locale));

export function AddToCart({ sku, locale, loose = false }: { sku: string; locale: Locale; loose?: boolean }) {
  const { busy, run, notice } = useCart();
  const [result, setResult] = useState<"added" | "failed">();
  const text = messages[locale];

  async function add() {
    setResult(undefined);
    const added = await run((cart) => changeCartLine(cart.checkout_id, cart.revision, sku, (cart.lines.find((line) => line.sku === sku)?.quantity ?? 0) + 1));
    setResult(added ? "added" : "failed");
  }

  return <div className="purchase">
    <Button className="w-full" disabled={busy} onClick={() => void add()}>{loose ? text.addLoose : text.add}</Button>
    {result === "added" && <p role="status">{text.added}</p>}
    {result === "failed" && notice && <p role="alert">{text[notice]}</p>}
  </div>;
}

function CartContents({ locale, currency, onNavigate }: Display & { onNavigate?: () => void }) {
  const { cart, busy, notice, run, refresh } = useCart();
  const text = messages[locale];
  const vi = locale === "vi";
  return <>
    {busy && <p role="status">{text.busy}</p>}
    {notice && <p role="alert">{text[notice]}</p>}
    {notice === "error" && <Button variant="outline" disabled={busy} onClick={() => void refresh()}>{text.retry}</Button>}
    {cart && !cart.lines.length && !cart.services.length && <p>{text.empty}</p>}
    {!!cart?.lines.length && <ul className="cart-lines" aria-label={text.title}>
      {cart.lines.map((line) => {
        const name = lineName(line, locale);
        const path = line.product_slug ? `/${line.includes_bike ? "bikes" : "gear"}/${encodeURIComponent(line.product_slug)}` : null;
        const options = Object.values(line.options).filter(Boolean).join(" · ");
        const price = currency === "VND" ? line.unit_vnd : line.unit_usd_minor;
        const available = inStock(line);
        const setQuantity = (quantity: number) => void run(() => changeCartLine(cart.checkout_id, cart.revision, line.sku, quantity));
        return <li className="card" key={line.sku}>
          <h2>{path ? <Link to={path} onClick={onNavigate}>{name}</Link> : name}</h2>
          {options && <p>{options}</p>}
          <small>{line.sku}</small>
          <p>{price === null ? (line.unit_vnd === null ? text.priceUnknown : text.currencyUnknown) : `${formatPrice(price, locale, currency)} · ${text.perUnit}`}</p>
          <small>{available < line.quantity ? text.noStock : text.stock(available)}</small>
          {line.weight_grams === null && <PickupOnly locale={locale} />}
          <div className="toolbar">
            <Button variant="outline" disabled={busy || !!line.bike_unit_id || line.quantity <= 1} aria-label={`${text.decrease}: ${name}`} onClick={() => setQuantity(line.quantity - 1)}>−</Button>
            <span><span className="sr-only">{text.quantity}: </span>{line.quantity}</span>
            <Button variant="outline" disabled={busy || !!line.bike_unit_id || line.quantity >= Math.min(available, 10) || line.unit_vnd === null} aria-label={`${text.increase}: ${name}`} onClick={() => setQuantity(line.quantity + 1)}>+</Button>
            <Button variant="ghost" disabled={busy} aria-label={`${text.remove}: ${name}`} onClick={() => setQuantity(0)}>{text.remove}</Button>
          </div>
        </li>;
      })}
    </ul>}
    {!!cart?.services.length && <section>
      <h2>{text.services}</h2>
      <ul className="cart-lines">{cart.services.map((service) => <li className="card" key={service.id}>
        <strong>{service.service}</strong>
        <p><time dateTime={service.starts_at}>{new Intl.DateTimeFormat(vi ? "vi-VN" : "en-US", { dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Ho_Chi_Minh" }).format(new Date(service.starts_at))}</time></p>
        <Button variant="ghost" disabled={busy} onClick={() => void run(() => removeCartService(cart.checkout_id, cart.revision, service.id))}>{text.remove}</Button>
      </li>)}</ul>
    </section>}
    {currency === "USD" && <RateCredit locale={locale} rate={cart?.usd_rate} />}
  </>;
}

export function CartTray({ locale, currency }: Display) {
  const { cart, refresh } = useCart();
  const [open, setOpen] = useState(false);
  const text = messages[locale];
  const count = cart ? cart.lines.reduce((total, line) => total + line.quantity, cart.services.length) : undefined;
  const label = `${text.title}${count === undefined ? "" : ` (${count})`}`;
  return <Sheet open={open} onOpenChange={(next) => { setOpen(next); if (next) void refresh(); }}>
    <SheetTrigger render={<Button variant="outline" size="sm" className="cart-trigger" />} aria-label={label}>
      <ShoppingBag aria-hidden="true" className="cart-trigger-icon" />
      <span className="cart-trigger-label">{label}</span>
    </SheetTrigger>
    <SheetContent className="cart-tray">
      <SheetHeader>
        <SheetTitle>{text.title}</SheetTitle>
        <SheetDescription>{text.noHold}</SheetDescription>
        <SheetClose render={<Button variant="outline" size="sm" />}>{text.close}</SheetClose>
      </SheetHeader>
      <div className="cart-tray-items"><CartContents locale={locale} currency={currency} onNavigate={() => setOpen(false)} /></div>
      <SheetFooter><Link to="/cart" onClick={() => setOpen(false)}>{text.page}</Link></SheetFooter>
    </SheetContent>
  </Sheet>;
}

export function CartPage({ locale, currency }: Display) {
  const { cart, busy, refresh } = useCart();
  const text = messages[locale];
  useEffect(() => { void refresh(); }, [refresh]);
  const problems = cart ? cartProblems(cart, locale) : [];
  return <section className="cart-page">
    <h1>{text.title}</h1>
    <p>{text.noHold}</p>
    <CartContents locale={locale} currency={currency} />
    {!busy && cart && (cart.lines.length > 0 || cart.services.length > 0) && (problems.length
      ? <p role="status">{problems.join(" ")} {locale === "vi" ? "Hãy giảm số lượng hoặc xóa món đó để thanh toán." : "Reduce the quantity or remove the item to check out."}</p>
      : <p><Link to="/checkout">{locale === "vi" ? "Tiếp tục thanh toán" : "Continue to checkout"}</Link></p>)}
  </section>;
}
