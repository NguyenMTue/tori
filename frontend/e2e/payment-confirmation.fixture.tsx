import { useState } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Route, Routes } from "react-router";
import { CheckoutPage } from "../src/checkout";
import type { CardConfirmation } from "../src/payment-confirmation";

const ConfirmTestCard: CardConfirmation = ({ clientSecret, onSubmitted }) => {
  const [failed, setFailed] = useState(false);
  const [busy, setBusy] = useState(false);

  async function confirm() {
    setBusy(true);
    setFailed(false);
    try {
      const response = await fetch(`/api/e2e/orders/${encodeURIComponent(clientSecret)}/capture`, { method: "POST" });
      if (response.status === 402) {
        setFailed(true);
        return;
      }
      onSubmitted();
    } catch {
      onSubmitted();
    } finally {
      setBusy(false);
    }
  }

  return <>
    {failed && <p role="alert">Test card declined. Try again.</p>}
    <button disabled={busy} onClick={() => void confirm()}>Confirm test card</button>
  </>;
};

createRoot(document.getElementById("root")!).render(<BrowserRouter><Routes>
  <Route path="/checkout" element={<CheckoutPage locale="vi" confirmation={ConfirmTestCard} />} />
  <Route path="*" element={<ResultNavigation />} />
</Routes></BrowserRouter>);

function ResultNavigation() {
  window.location.reload();
  return null;
}
