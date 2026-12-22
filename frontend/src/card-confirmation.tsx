import { CheckoutElementsProvider, PaymentElement, useCheckoutElements } from "@stripe/react-stripe-js/checkout";
import type { Stripe } from "@stripe/stripe-js";
import { loadStripe } from "@stripe/stripe-js/pure";
import { useRef, useState } from "react";
import type { Locale } from "./api";
import { Button } from "./components/ui/button";
import type { CardConfirmation } from "./payment-confirmation";

const messages = {
  vi: {
    loading: "Đang tải biểu mẫu thanh toán…", unavailable: "Không thể mở biểu mẫu thanh toán. Hãy xem trạng thái đơn hàng.",
    pay: (amount: string) => `Thanh toán ${amount}`, paying: "Đang xác nhận thanh toán…",
    failed: "Chưa thể xác nhận thanh toán. Hãy xem trạng thái đơn hàng trước khi thử lại.",
    declined: "Thẻ bị từ chối. Hãy dùng thẻ khác hoặc liên hệ ngân hàng phát hành thẻ.",
    declines: {
      insufficient_funds: "Thẻ không đủ số dư. Hãy dùng thẻ khác.",
      expired_card: "Thẻ đã hết hạn. Hãy dùng thẻ khác.",
      incorrect_cvc: "Mã bảo mật (CVC) không đúng. Hãy kiểm tra và thử lại.",
      incorrect_number: "Số thẻ không đúng. Hãy kiểm tra và thử lại.",
      processing_error: "Ngân hàng chưa xử lý được thẻ. Hãy thử lại sau ít phút.",
      authentication_required: "Ngân hàng cần bạn xác thực giao dịch. Hãy thử lại và hoàn tất bước xác thực.",
    } as Record<string, string>,
  },
  en: {
    loading: "Loading the payment form…", unavailable: "The payment form could not load. Check your order status.",
    pay: (amount: string) => `Pay ${amount}`, paying: "Confirming payment…",
    failed: "Payment could not be confirmed. Check your order status before trying again.",
    declined: "Your card was declined. Use another card or contact your card issuer.",
    declines: {
      insufficient_funds: "Your card has insufficient funds. Use another card.",
      expired_card: "Your card has expired. Use another card.",
      incorrect_cvc: "The security code (CVC) is incorrect. Check it and try again.",
      incorrect_number: "The card number is incorrect. Check it and try again.",
      processing_error: "Your bank could not process the card. Try again in a few minutes.",
      authentication_required: "Your bank needs you to authenticate this payment. Try again and complete the check.",
    } as Record<string, string>,
  },
};

const key = import.meta.env.VITE_STRIPE_PUBLISHABLE_KEY;
const stripeByLocale = new Map<Locale, Promise<Stripe | null>>();

function stripeFor(locale: Locale) {
  let stripe = stripeByLocale.get(locale);
  if (!stripe) {
    stripe = loadStripe(key, { locale });
    stripeByLocale.set(locale, stripe);
    // A failed load must not be reused when the customer comes back to pay.
    stripe.catch(() => stripeByLocale.delete(locale));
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

  async function submit() {
    if (checkout.type !== "success" || !ready || !checkout.checkout.canConfirm || submitting.current) return;
    submitting.current = true;
    setBusy(true);
    setError(undefined);
    try {
      const result = await checkout.checkout.confirm({ redirect: "if_required" });
      // Codes without their own message, such as a stolen card, stay a generic decline.
      if (result.type === "error") setError(result.error.code === "paymentFailed"
        ? text.declines[result.error.paymentFailed.declineCode ?? ""] ?? text.declined : text.failed);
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
  return <div>
    <PaymentElement onReady={() => setReady(true)} onLoadError={() => setError(text.unavailable)} />
    {error && <p role="alert">{error}</p>}
    <Button type="button" disabled={!ready || !checkout.checkout.canConfirm || busy} onClick={() => void submit()}>
      {busy ? text.paying : text.pay(checkout.checkout.total.total.amount)}
    </Button>
  </div>;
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
