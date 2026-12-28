# Kịch bản kiểm tra sau khi deploy (Smoke Test)

Áp dụng sau mỗi lần deploy bản mới từ `main` lên môi trường chạy thật.
Chạy đủ trên **2 thiết bị**: máy tính (Windows / trình duyệt desktop) và điện thoại (mobile), sau đó dán kết quả vào Issue theo mẫu ở cuối tệp.

## Thông tin phiên kiểm tra
- Địa chỉ kiểm tra: `https://18-142-200-120.sslip.io` (hoặc tên miền hiện tại)
- Lưu ý bản đầu (`74eeb15`): chưa bật trả thẻ (Stripe), trả tiền mặt (COD), gửi mail, đăng nhập Google/Facebook và trợ lý AI. Các bước phụ thuộc tính năng chưa bật được ghi chú là **Chưa áp dụng (N/A)** cho tới khi bật.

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
  - *Khi chưa bật thanh toán:* trang phải báo rõ lý do chưa thể thanh toán (không treo loading, không báo lỗi khó hiểu hoặc trắng trang).
  - *Khi đã bật thanh toán (chế độ thử):* điền thông tin nhận hàng và đặt **1 đơn thử**, xác nhận tạo đơn thành công và hiện mã đơn.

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
Trong quá trình kiểm tra, ghi lại mọi điểm bất thường kèm **ảnh chụp màn hình** và **thiết bị/trình duyệt**:
- **Lỗi chức năng:** bấm không phản hồi, lỗi 4xx/5xx, trắng trang, sai số liệu.
- **Độ chậm:** màn hình hoặc mô hình 3D tải lâu bất thường, giật/lag trên điện thoại.
- **Khó hiểu / giao diện:** chữ bị cắt, nút khó bấm trên màn hình nhỏ, thông báo lỗi chưa rõ ý, dịch sót VI/EN.

---

## Mẫu báo cáo dán vào Issue mỗi lần deploy

```markdown
### Kết quả kiểm tra sau deploy — commit `<mã-commit>` (`YYYY-MM-DD HH:mm`)
- **Địa chỉ:** `https://...`
- **Thiết bị đã thử:**
  - Desktop: Windows (trình duyệt ...)
  - Mobile: iOS / Android (trình duyệt ...)

| Hạng mục | Windows (Desktop) | Điện thoại (Mobile) | Ghi chú |
| --- | --- | --- | --- |
| 1. Trang chủ, HTTPS, VI/EN, Sáng/Tối | Đạt / Lỗi | Đạt / Lỗi | |
| 2. Danh sách xe, lọc, chi tiết, chọn cỡ | Đạt / Lỗi | Đạt / Lỗi | |
| 3. Giỏ hàng & bước thanh toán | Đạt / Lỗi | Đạt / Lỗi | |
| 4. Tìm cỡ, so sánh 2 xe, ráp thử | Đạt / Lỗi | Đạt / Lỗi | |
| 5. Đăng nhập & tài khoản | Đạt / N/A | Đạt / N/A | |
| 6. Khu vực quản trị (`/admin`) | Đạt / N/A | Đạt / N/A | |

#### Chỗ lỗi, chậm hoặc khó hiểu (kèm ảnh chụp)
1. **[Thiết bị - Mục số]** Mô tả ngắn vấn đề + cách lặp lại.
   *(dán ảnh chụp tại đây)*
```
