import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import type { Page } from "@playwright/test";

const password = "aftercare-fixture";
const origin = (page: Page) => ({ Origin: new URL(page.url()).origin });

async function signIn(page: Page, email: string) {
  await page.goto("/");
  const login = await page.request.post("/api/auth/login", { headers: origin(page), data: { email, password } });
  expect(login.ok(), await login.text()).toBe(true);
}

async function accessible(page: Page, name: string) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
  await page.screenshot({ path: test.info().outputPath(`${name}.png`), fullPage: true });
}

/** Up to the review step with a sensor of the Ho Chi Minh City store, collected at the counter. */
async function review(page: Page) {
  const cart = await (await page.request.get("/api/cart")).json();
  const line = await page.request.put("/api/cart/lines/TORI-WAHOO-RPM-CADENCE-SENSOR-1", {
    headers: origin(page), data: { checkout_id: cart.checkout_id, revision: cart.revision, quantity: 1 },
  });
  expect(line.ok(), await line.text()).toBe(true);
  await page.goto("/checkout");
  await page.getByRole("textbox", { name: "Họ và tên" }).fill("Cash Buyer");
  await page.getByRole("textbox", { name: "Email" }).fill("cash-buyer@example.test");
  await page.getByRole("textbox", { name: "Điện thoại" }).fill(test.info().project.name === "phone" ? "0900000021" : "0900000022");
  await page.getByRole("button", { name: "Tiếp tục", exact: true }).click();
  await page.getByRole("combobox", { name: "Cửa hàng", exact: true }).selectOption({ label: "Thành phố Hồ Chí Minh" });
  await page.getByRole("button", { name: "Kiểm tra đơn", exact: true }).click();
  await page.getByRole("combobox", { name: "Giờ nhận hàng" }).selectOption({ index: 1 });
  await page.getByRole("button", { name: "Kiểm tra đơn", exact: true }).click();
}

test("a customer chooses to pay on receipt and the order says what is due", async ({ page, isMobile }) => {
  await page.emulateMedia({ reducedMotion: "reduce", colorScheme: isMobile ? "dark" : "light" });
  await signIn(page, `cash-${isMobile ? "phone" : "desktop"}@example.test`);
  await review(page);
  const cash = page.getByRole("radio", { name: /Trả tiền mặt tại quầy khi nhận hàng/ });
  await expect(page.getByRole("radio", { name: "Trả bằng thẻ ngay bây giờ" })).toBeChecked();
  await cash.focus();
  await page.keyboard.press("Space");
  await expect(cash).toBeChecked();
  await accessible(page, "checkout-cash");
  await page.getByRole("button", { name: "Đặt hàng, trả tiền khi nhận" }).click();
  await expect(page).toHaveURL(/\/orders\/[^/]+\/result$/);
  await expect(page.getByText(/Chưa thanh toán\. Hãy trả .* tiền mặt khi nhận hàng\./)).toContainText(/Trả tại quầy của cửa hàng nhận hàng, chậm nhất .*Sau giờ này đơn bị hủy\./);
  await accessible(page, "order-cash");
});

test("a guest reads why cash is not offered", async ({ page }) => {
  await page.goto("/");
  await review(page);
  await expect(page.getByText("Hãy đăng nhập nếu bạn muốn trả tiền khi nhận hàng.")).toBeVisible();
  await expect(page.getByRole("radio")).toHaveCount(0);
  await accessible(page, "checkout-guest");
});

for (const [reason, sentence] of [
  ["delivery_total", "Khi giao tận nơi, chỉ đơn dưới 1.000.000 ₫ mới được trả khi nhận."],
  ["transfer", "Hàng phải chuyển từ cửa hàng khác tới nên đơn này phải trả bằng thẻ."],
]) test(`the server's reason ${reason} replaces the choice`, async ({ page }) => {
  await page.goto("/");
  await page.route("**/api/checkout/payment-methods", (route) => route.fulfill({ json: { cash_methods: ["cash_pickup", "cash_delivery"], cash_sign_in_required: false } }));
  await page.route("**/api/quotes/preview", (route) => route.request().postDataJSON().payment_method
    ? route.fulfill({ status: 409, json: { detail: { code: "cash_ineligible", reason, revision: 1 } } }) : route.continue());
  await review(page);
  await expect(page.getByText(sentence)).toBeVisible();
  await expect(page.getByRole("radio")).toHaveCount(0);
});

test("a fourth unpaid cash order is refused in the choice", async ({ page, isMobile }) => {
  await signIn(page, `cash-${isMobile ? "phone" : "desktop"}@example.test`);
  await page.route("**/api/orders", (route) => route.fulfill({ status: 409, json: { detail: { code: "cash_phone_limit" } } }));
  await review(page);
  await page.getByRole("radio", { name: /Trả tiền mặt tại quầy khi nhận hàng/ }).click();
  await expect(page.getByRole("radio", { name: /Trả tiền mặt/ })).toBeChecked();
  await page.getByRole("button", { name: "Đặt hàng, trả tiền khi nhận" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "Số điện thoại này đang có 3 đơn chưa trả tiền." })).toBeVisible();
  await expect(page.getByRole("radio", { name: "Trả bằng thẻ ngay bây giờ" })).toBeEnabled();
  await accessible(page, "checkout-phone-limit");
  // The account's own limit is known before the order is sent.
  await page.route("**/api/quotes/preview", (route) => route.request().postDataJSON().payment_method
    ? route.fulfill({ status: 409, json: { detail: { code: "cash_order_limit" } } }) : route.continue());
  await page.getByRole("button", { name: "Đặt hàng, trả tiền khi nhận" }).click();
  await expect(page.getByText("Bạn đang có 3 đơn chưa trả tiền.")).toBeVisible();
  await page.getByRole("radio", { name: "Trả bằng thẻ ngay bây giờ" }).click();
  await expect(page.getByRole("button", { name: "Đặt hàng, trả tiền khi nhận" })).toHaveCount(0);
});
