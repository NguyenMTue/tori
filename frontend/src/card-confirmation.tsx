import { CheckoutElementsProvider, PaymentElement, useCheckoutElements } from "@stripe/react-stripe-js/checkout";
import type { Stripe } from "@stripe/stripe-js";
import { loadStripe } from "@stripe/stripe-js/pure";
import { useRef, useState } from "react";
import type { FormEvent } from "react";
import type { Locale } from "./api";
import { Button } from "./components/ui/button";
import type { CardConfirmation } from "./payment-confirmation";

const messages = {
  vi: {
    loading: "Đang tải biểu mẫu thanh toán…", unavailable: "Không thể mở biểu mẫu thanh toán. Hãy xem trạng thái đơn hàng.",
    pay: (amount: string) => `Thanh toán ${amount}`, paying: "Đang xác nhận thanh toán…",
    failed: "Chưa thể xác nhận thanh toán. Hãy xem trạng thái đơn hàng trước khi thử lại.",
  },
  en: {
    loading: "Loading the payment form…", unavailable: "The payment form could not load. Check your order status.",
    pay: (amount: string) => `Pay ${amount}`, paying: "Confirming payment…",
    failed: "Payment could not be confirmed. Check your order status before trying again.",
  },
};

const key = import.meta.env.VITE_STRIPE_PUBLISHABLE_KEY;
const stripeByLocale = new Map<Locale, Promise<Stripe | null>>();

function stripeFor(locale: Locale) {
  let stripe = stripeByLocale.get(locale);
  if (!stripe) {
    stripe = loadStripe(key, { locale });
    stripeByLocale.set(locale, stripe);
  }
  return stripe;
}

function CardForm({ locale, onSubmitted }: { locale: Locale; onSubmitted: () => void }) {
  const checkout = useCheckoutElements();
  const text = messages[locale];
  const [ready, setReady] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const submitting = useRef(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (checkout.type !== "success" || !ready || !checkout.checkout.canConfirm || submitting.current) return;
    submitting.current = true;
    setBusy(true);
    setError(undefined);
    try {
      const result = await checkout.checkout.confirm({ redirect: "if_required" });
      if (result.type === "error") setError(result.error.message || text.failed);
      else onSubmitted();
    } catch {
      setError(text.failed);
    } finally {
      submitting.current = false;
      setBusy(false);
    }
  }

  if (checkout.type === "error") return <p role="alert">{text.unavailable}</p>;
  if (checkout.type !== "success") return <p role="status">{text.loading}</p>;
  return <form onSubmit={(event) => void submit(event)}>
    <PaymentElement onReady={() => setReady(true)} onLoadError={() => setError(text.unavailable)} />
    {error && <p role="alert">{error}</p>}
    <Button type="submit" disabled={!ready || !checkout.checkout.canConfirm || busy}>
      {busy ? text.paying : text.pay(checkout.checkout.total.total.amount)}
    </Button>
  </form>;
}

export const cardConfirmation: CardConfirmation | undefined = typeof key === "string" && /^pk_test_.+/.test(key)
  ? ({ clientSecret, locale, dark, onSubmitted }) => (
      <CheckoutElementsProvider key={locale} stripe={stripeFor(locale)} options={{
        clientSecret, elementsOptions: { appearance: { theme: dark ? "night" : "stripe" } },
      }}>
        <CardForm locale={locale} onSubmitted={onSubmitted} />
      </CheckoutElementsProvider>
    )
  : undefined;
