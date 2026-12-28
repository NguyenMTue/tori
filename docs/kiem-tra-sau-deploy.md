# Kịch bản kiểm tra sau khi deploy (Smoke Test)

Áp dụng sau mỗi lần deploy bản mới từ `main` lên môi trường chạy thật.
Chạy đủ trên **2 thiết bị**: máy tính (Windows / trình duyệt desktop) và điện thoại (mobile), sau đó dán kết quả vào Issue theo mẫu ở cuối tệp.

## Thông tin phiên kiểm tra
- Địa chỉ kiểm tra: `https://18-142-200-120.sslip.io` (hoặc tên miền hiện tại)
- The initial deployment (`74eeb15`) had card, cash, email, Google/Facebook sign-in, and AI disabled. That is historical only: the owner has since enabled Stripe test cards. Before testing, use the deployment notes or ask the deploy owner to confirm which payment methods should be enabled for the deployed commit. Record each method as enabled or disabled in the report. Mark N/A only for an intentionally disabled method; an expected method that is missing or unavailable is a failure.

---

## Phần A — Kiểm tra luồng khách hàng (bắt buộc mọi lần deploy)

### 1. Trang chủ, HTTPS, ngôn ngữ và giao diện
- [ ] Mở địa chỉ bằng `http://...` → tự động chuyển sang `https://...`, trình duyệt báo chứng chỉ hợp lệ.
- [ ] Trang hiển thị rõ thông báo đây là **đồ án** và **thanh toán ở chế độ thử**.
- [ ] Chuyển ngôn ngữ **VI / EN** → chữ trên thanh điều hướng, nội dung chính và nhãn nút đổi đồng bộ, không vỡ bố cục.
- [ ] Chuyển giao diện **Sáng / Tối** → chữ, nền, viền và biểu tượng đủ độ tương phản, không bị tàng hình hoặc chói.

### 2. Danh sách xe, bộ lọc và trang chi tiết
- [ ] Mở danh sách xe → tải đủ sản phẩm, ảnh hiển thị đúng (không lỗi ảnh vỡ).
- [ ] Thử ít nhất 2 tiêu chí lọc (loại xe, mức giá, trạng thái...) → kết quả cập nhật đúng, xóa lọc quay lại danh sách đầy đủ.
- [ ] Mở trang chi tiết 1 mẫu xe → xem thông số, ảnh, giá.
- [ ] Chọn **cỡ xe (size)** → trạng thái chọn hiển thị rõ, tồn kho/nút thêm vào giỏ cập nhật theo cỡ đã chọn.

### 3. Giỏ hàng và bước thanh toán
- [ ] Nhấn **Thêm vào giỏ** → số lượng giỏ hàng tăng, mở giỏ thấy đúng xe, cỡ và đơn giá.
- [ ] Tăng/giảm số lượng hoặc xóa sản phẩm trong giỏ → tổng tiền tính lại chính xác.
- [ ] Đi tới bước **Thanh toán**:
  - If no methods are expected, verify that checkout clearly explains why payment is unavailable, without an endless spinner, unclear error, or blank page.
  - If card is expected, place a test order for full payment by card using only the [Stripe test card in the demo guide](kich-ban-demo.md#người-3-khách-mua-hàng-400600-cửa-sổ-b). Never use a real card. Cash, a deposit, or an order reference alone does not pass the card check: verify both **order confirmed** and **payment paid** on the result page. If the result is pending or checking, report it separately as pending, not passed, and do not pay again for that order.
  - If cash is expected, place a separate test order and verify the order is confirmed and the balance is due at pickup.

### 4. Các công cụ hỗ trợ mua xe
- [ ] **Tìm cỡ (Size finder):** nhập chiều cao/thông số → trả về cỡ gợi ý hợp lý, có thể chuyển tiếp sang xem xe.
- [ ] **So sánh hai xe:** chọn 2 mẫu xe → bảng so sánh hiển thị đủ thông số, dễ đọc trên cả màn hình điện thoại (không bị tràn/cắt mất cột).
- [ ] **Ráp thử (Configurator / 3D):** tải được giao diện ráp thử, đổi được ít nhất 2 tùy chọn (màu/phụ kiện/cấu hình), khung xem cập nhật ổn định và ghi chú tốc độ tải trên điện thoại.

---

## Phần B — Tài khoản và quản trị (chạy theo tính năng đã bật)

### 5. Đăng nhập / Đăng xuất
- [ ] Đăng nhập bằng tài khoản thường (email/mật khẩu) → vào được trang tài khoản, giữ phiên khi tải lại trang (`F5`), đăng xuất sạch phiên.
- [ ] *(Khi đã bật)* Đăng nhập bằng Google / Facebook.

### 6. Khu vực quản trị (`/admin`)
- [ ] Tài khoản khách thường truy cập `/admin` → bị chặn đúng quyền.
- [ ] Đăng nhập tài khoản quản trị/nhân viên → mở được màn hình quản trị, xem được danh sách đơn hàng/dịch vụ, không báo lỗi console hay trắng trang.

---

## Phần C — Ghi nhận lỗi, độ chậm và trải nghiệm
Use only synthetic customer and contact details for test orders. For each issue, record the device, browser, and reproduction steps. Before posting a screenshot to a public issue, crop out or redact personal data (including names, addresses, phone numbers, and email addresses), private links or order identifiers, and payment details. If the screenshot cannot be shared safely, post a text-only reproduction and omit the same sensitive details.
- **Lỗi chức năng:** bấm không phản hồi, lỗi 4xx/5xx, trắng trang, sai số liệu.
- **Độ chậm:** màn hình hoặc mô hình 3D tải lâu bất thường, giật/lag trên điện thoại.
- **Khó hiểu / giao diện:** chữ bị cắt, nút khó bấm trên màn hình nhỏ, thông báo lỗi chưa rõ ý, dịch sót VI/EN.

---

## Mẫu báo cáo dán vào Issue mỗi lần deploy

```markdown
### Kết quả kiểm tra sau deploy — commit `<mã-commit>` (`YYYY-MM-DD HH:mm`)
- **Địa chỉ:** `https://...`
- **Expected payment methods for this commit:** card (enabled / disabled), cash (enabled / disabled), other methods (list and status).
- **Thiết bị đã thử:**
  - Desktop: Windows (trình duyệt ...)
  - Mobile: iOS / Android (trình duyệt ...)

| Hạng mục | Windows (Desktop) | Điện thoại (Mobile) | Ghi chú |
| --- | --- | --- | --- |
| 1. Trang chủ, HTTPS, VI/EN, Sáng/Tối | Đạt / Lỗi | Đạt / Lỗi | |
| 2. Danh sách xe, lọc, chi tiết, chọn cỡ | Đạt / Lỗi | Đạt / Lỗi | |
| 3. Giỏ hàng & bước thanh toán | Đạt / Lỗi | Đạt / Lỗi | |
| 3a. Full test-card payment | Pass / Fail / Pending / N/A | Pass / Fail / Pending / N/A | Order and payment status only; no order ID |
| 4. Tìm cỡ, so sánh 2 xe, ráp thử | Đạt / Lỗi | Đạt / Lỗi | |
| 5. Đăng nhập & tài khoản | Đạt / N/A | Đạt / N/A | |
| 6. Khu vực quản trị (`/admin`) | Đạt / N/A | Đạt / N/A | |

#### Chỗ lỗi, chậm hoặc khó hiểu
1. **[Thiết bị - Mục số]** Mô tả ngắn vấn đề + cách lặp lại.
   *(Optional: attach a cropped or redacted screenshot only if safe to share.)*
```
