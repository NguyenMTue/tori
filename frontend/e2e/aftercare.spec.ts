import { expect, test } from "@playwright/test";

test("selects only eligible shipment and received unit, reviewing the order after a stale edit", async ({ page }) => {
  const path = "/orders/aftercare-browser-fixture";
  const returnedUnit = { unit_id: "bike-one", cutoff_at: "2027-01-20T17:00:00Z", change_of_mind: true };
  const order = {
    id: "aftercare-browser-fixture", state: "kept", revision: 4, currency: "VND", total_minor: 250_000, fee_minor: 50_000, discount_minor: 0,
    appointment: null, pickup_store_id: null, can_book: false, workshop_management: true,
    lines: [{ id: "bike", name: "Fixture Bike", quantity: 2, size: "M", finish: null }],
    units: [
      { id: "bike-one", line_id: "bike", shipment_id: "received", disposition: "active", net_minor: 100_000 },
      { id: "bike-two", line_id: "bike", shipment_id: "unsent", disposition: "active", net_minor: 100_000 },
    ],
    shipments: [
      { id: "received", status: "delivered", promised_on: "2027-01-11", tracking: "TRACK" },
      { id: "unsent", status: "preparing", promised_on: "2027-01-12", tracking: null },
    ],
    workshop: [{ id: "visit", state: "booked", name: "Quick Check", starts_at: "2027-01-20T00:00:00Z", net_minor: 190_000 }],
    transfers: [], refunds: [] as { amount_minor: number; status: string; includes_delivery_fee: boolean }[],
    aftercare: {
      cancel_pickup: false, cancel_shipment_ids: ["unsent"], return_units: [returnedUnit],
      return_claims: [] as { id: string; unit_id: string; status: string; requested_at: string }[],
    },
  };
  await page.route(`**/api${path}`, (route) => route.fulfill({ json: order }));
  const cancelKeys: string[] = [];
  await page.route(`**/api${path}/cancel`, (route) => {
    cancelKeys.push(route.request().headers()["idempotency-key"]);
    if (cancelKeys.length === 1) {
      expect(route.request().postDataJSON()).toEqual({ revision: 4, shipment_ids: ["unsent"] });
      order.revision = 5;
      return route.fulfill({ status: 409, json: { detail: { code: "order_changed", revision: 5 } } });
    }
    expect(route.request().postDataJSON()).toEqual({ revision: 5, shipment_ids: ["unsent"] });
    order.revision = 6;
    order.shipments[1].status = "cancelled";
    order.aftercare.cancel_shipment_ids = [];
    order.refunds.push({ amount_minor: 100_000, status: "due", includes_delivery_fee: false });
    return route.fulfill({ json: { revision: 6, refund_minor: 100_000, refund_pending: true } });
  });
  await page.route(`**/api${path}/returns`, (route) => {
    expect(route.request().headers()["idempotency-key"]).toBeTruthy();
    expect(route.request().postDataJSON()).toEqual({ revision: 6, unit_ids: ["bike-one"], reason: "Wrong size ordered", issue: "change_of_mind" });
    order.revision = 7;
    order.aftercare.return_units = [];
    order.aftercare.return_claims = [{ id: "claim", unit_id: "bike-one", status: "requested", requested_at: "2027-01-13T05:00:00Z" }];
    return route.fulfill({ status: 201, json: { claim_ids: ["claim"] } });
  });
  await page.goto(path);
  await expect(page.getByRole("link", { name: "Quản lý lịch hẹn" })).toHaveAttribute("href", "/workshop/bookings/visit");
  const shipment = page.getByRole("checkbox", { name: /Kiện hàng 2.*Món 2/ });
  const confirm = page.getByRole("checkbox", { name: "Tôi muốn hủy các món hàng này" });
  const cancel = page.getByRole("button", { name: "Hủy các kiện hàng đã chọn" });
  await expect(page.getByRole("checkbox", { name: /Kiện hàng 1/ })).toHaveCount(0);
  await shipment.check();
  await confirm.check();
  await cancel.click();
  await expect(page.getByRole("alert")).toContainText("Đơn hàng hoặc điều kiện đã thay đổi");
  await expect(cancel).toBeDisabled();
  await shipment.check();
  await confirm.check();
  await cancel.click();
  await expect(page.getByText(/Chờ hoàn tiền — chưa hoàn/)).toBeVisible();
  expect(cancelKeys[0]).not.toEqual(cancelKeys[1]);
  await page.getByRole("combobox", { name: "Loại yêu cầu trả hàng" }).selectOption("change_of_mind");
  await expect(page.getByRole("checkbox", { name: /Fixture Bike.*Món 2/ })).toHaveCount(0);
  await page.getByRole("checkbox", { name: /Fixture Bike.*Món 1.*Hạn đổi ý/ }).check();
  const send = page.getByRole("button", { name: "Gửi yêu cầu trả hàng" });
  await expect(send).toBeDisabled();
  await page.getByRole("textbox", { name: "Lý do trả hàng" }).fill("Wrong size ordered");
  await send.click();
  await expect(page.getByText(/Fixture Bike.*Món 1.*Chờ xem xét/)).toBeVisible();
  await expect(page.getByText("Đã nhận yêu cầu trả hàng. Việc gửi yêu cầu không đồng nghĩa với hoàn tiền.")).toBeVisible();
  order.refunds[0].status = "succeeded";
  await page.getByRole("button", { name: "Cập nhật trạng thái" }).click();
  await expect(page.getByText(/Đã hoàn tiền/)).toBeVisible();
  await expect(page.getByText(/Chờ hoàn tiền — chưa hoàn/)).toHaveCount(0);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(page.viewportSize()!.width);
});
