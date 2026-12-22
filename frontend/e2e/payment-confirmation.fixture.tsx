import { useState } from "react";
import type { CardConfirmation } from "../src/payment-confirmation";

export const cardConfirmation: CardConfirmation = ({ clientSecret, onSubmitted }) => {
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
