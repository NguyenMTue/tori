import re
import unicodedata
from collections.abc import Iterable


def fold(value: str) -> str:
    return "".join(
        char
        for char in unicodedata.normalize("NFKD", value.casefold().replace("đ", "d"))
        if not unicodedata.combining(char)
    )


_shop_words = frozenset(
    fold("""
    chào tôi tui mình bạn shop bên tori nhà cửa hàng cần muốn có không là này kia nào đây đó
    đạp xe đường phố trường địa hình đua sỏi đá gấp gọn cất tủ hẹp chung cư chật điện pin
    lực trợ đi làm chạy dạo tập thể thao leo núi xa gần trường trẻ con bé lớn người nam nữ
    dành phù hợp gợi ý tìm xem hỏi kiểm tra giới thiệu chọn loại kiểu mẫu hiệu cho giúp với
    và hay hoặc hơn nhất ở tới đến đâu dưới trên tầm khoảng trong ngoài qua lại cùng chỉ mỗi
    chiếc cái bộ đôi lấy mua rẻ mắc đắt thấp cao tối đa thiểu thay sửa được dùng sử dụng mang
    giá ngân sách tiền giá bán triệu nghìn ngàn tr củ k vnd đồng bao nhiêu mấy nặng nhẹ ký kg
    cao chiều dài rộng cơ thể số cỡ kích thước size vừa khung vành carbon nhôm thép inch mm cm
    m xs s ml l xl xxs xxl one màu đen trắng đỏ xanh vàng bạc xám tím hồng cam
    bánh lốp xăm săm van ruột treo gầm tay lái cùi đề phanh bàn đạp đùi đĩa xích líp trục
    cổ ghi đông ys yên cọc lắp gắn tương thích phụ tùng bao tay găng giày áo quần dài ngắn
    mũ bảo hiểm an toàn khóa bơm mini dụng cụ bộ sạc đèn hậu trước bình nước chai túi gọng
    đồng hồ gps máy tính cảm biến tốc độ công suất nhịp dung tích ml lít chứa vật liệu
    so sánh khác giống theo thông tin không có sẵn còn hết tồn kho hcm tphcm hanoi hcmc hà nội
    sài gòn hồ chí minh lấy nhận giao chuyển vận đặt đơn của tôi mình thanh toán hủy hoàn
    giảm lỗi bảo hành đổi trả giờ mở đóng xưởng liên hệ hỗ trợ nhân viên thật chuyện gặp nói
    xác nhận thêm vào giỏ mua hàng làm ơn nhé dùm luôn mới đang rồi ok english tiếng việt
    yes no i me my want need find search looking for a an the and or to in on at from with
    can could would you please have do does is are how what where when which this that it
    bikes bicycle cycling riding ride mountain road city touring hybrid electric folding
    commuter gravel trail kids child adult helmet accessory wear jersey pump lock light
    rear front water bottle cage phone mount gps computer tyre tire pedal saddle seatpost
    handlebar clamp brake lever tool chain sensor shoes frame wheel fork hi hello hey thanks
    help compare versus vs price cheap cheapest expensive budget under below over between
    stock available availability size height weight chart fit compatibility install wide
    waterproof battery range specs geometry capacity suspension warranty store open hours
    pickup ship delivery workshop staff support human agent order orders status checkout cart
    add buy take confirm cancel refund return discount pay minutes today yesterday million
    thousand usd dollars usd vnd vietnamese english
    """).split()
)
_tokens = re.compile(r"[^\W_]+(?:[-.,][0-9]+)*", re.UNICODE)
_unsafe_punctuation = re.compile(r"[^\w\s,.;!?:+%₫×/\-]", re.UNICODE)
_private_spans = re.compile(
    r"[^\s]*@[^\s]*|https?://\S+|\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b"
    r"|\b(?:tr|order)[-#][\w-]+"
    r"|(?<!\w)(?:\+?84|0)(?:[ .()\-]*\d){8,10}(?!\d)"
    r"|\b(?:tên (?:tôi|mình) là|tôi tên(?: là)?|mình tên(?: là)?|my name is|"
    r"địa chỉ|address|số điện thoại|phone number)\b[^\n;!?]*",
    re.IGNORECASE,
)


def model_text(message: str, public_product_names: Iterable[str]) -> str:
    message = _private_spans.sub("[private]", unicodedata.normalize("NFKC", message))
    public = {
        fold(match.group())
        for name in public_product_names
        for match in _tokens.finditer(name)
    }

    def permitted(match: re.Match[str]) -> str:
        word = match.group()
        key = fold(word)
        if key in _shop_words or key in public or key == "private":
            return word
        if re.fullmatch(
            r"\d{1,4}(?:[.,]\d{1,3}){0,2}(?:cm|mm|kg|k|m\d{2}|x\d{1,3}c?|đ)?",
            word,
            re.IGNORECASE,
        ):
            return word
        if re.fullmatch(r"\d{5,9}", word) and re.match(
            r"\s*(?:vnd|đ|đồng|₫)\b", message[match.end() :], re.IGNORECASE
        ):
            return word
        return "[private]"

    projected = _tokens.sub(permitted, message)
    return _unsafe_punctuation.sub("", projected).strip()
