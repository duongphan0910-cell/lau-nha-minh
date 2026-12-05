
import json
import io
import uuid
import hmac
from datetime import datetime
from zoneinfo import ZoneInfo
import qrcode
import os
import sqlite3
from pathlib import Path
from contextlib import closing

import streamlit as st
from google import genai

st.set_page_config(
    page_title="Lẩu Nhà Mình",
    page_icon="🍲",
    layout="wide"
)

DB = Path(__file__).with_name("lau_nha_minh.db")

ROWS = [
    ("Lẩu Thái chua cay", "Nồi lẩu", 189000, "2–3 người",
     "Nước lẩu chua cay, đồ nhúng gọi riêng.",
     "Chưa xác minh công thức nước dùng và gia vị.", "🌶️"),
    ("Lẩu nấm thanh ngọt", "Nồi lẩu", 159000, "2–3 người",
     "Nước lẩu nấm không cay.",
     "Cần kiểm tra thành phần nước dùng và nước chấm.", "🍄"),
    ("Ba chỉ bò", "Đồ nhúng", 69000, "150 g",
     "Thịt bò thái lát.",
     "Cần kiểm tra gia vị ướp và dụng cụ dùng chung.", "🥩"),
    ("Tôm tươi", "Đồ nhúng", 79000, "150 g",
     "Tôm dùng để nhúng lẩu.",
     "Có tôm thuộc nhóm giáp xác.", "🦐"),
    ("Đậu hũ non", "Đồ nhúng", 25000, "1 phần",
     "Đậu hũ mềm.",
     "Cần xác nhận thành phần đậu nành trên nhãn.", "🥢"),
    ("Rau lẩu tổng hợp", "Rau và mì", 29000, "1 phần",
     "Rau ăn kèm lẩu.",
     "Chưa xác minh đầy đủ thành phần.", "🥬"),
    ("Mì trứng", "Rau và mì", 10000, "1 vắt",
     "Mì dùng để nhúng lẩu.",
     "Cần kiểm tra nhãn về trứng và lúa mì.", "🍜"),
    ("Trà tắc", "Nước uống", 15000, "1 ly",
     "Nước uống giải khát.",
     "Chưa xác minh đầy đủ công thức.", "🍹"),
]

MENU = {
    r[0]: dict(zip(
        ("nhom", "gia", "phan", "mo_ta", "di_ung", "icon"),
        r[1:]
    )) for r in ROWS
}
# CO SO DU LIEU GIA LAP PHUC VU DO AN

CHI_TIET_MON = {
    "Lẩu Thái chua cay": {
        "nguyen_lieu": [
            "Nước hầm gà", "Sả", "Riềng",
            "Lá chanh", "Cà chua"
        ],
        "gia_vi": [
            "Nước mắm", "Sa tế tôm",
            "Đường", "Nước cốt chanh", "Muối"
        ],
        "cong_thuc": "Hầm nước dùng gà, thêm sả, riềng, "
                     "lá chanh, cà chua và gia vị.",
        "nha_cung_cap": "Nông sản An Phú, Gia vị Việt Hương",
        "xuat_xu": "Việt Nam",
        "chat_gay_di_ung": ["Cá", "Giáp xác"],
        "do_cay": "3/5",
        "an_chay": False,
        "khau_vi": "Chua cay"
    },

    "Lẩu nấm thanh ngọt": {
        "nguyen_lieu": [
            "Nấm hương", "Nấm kim châm",
            "Củ cải trắng", "Bắp ngọt"
        ],
        "gia_vi": [
            "Muối", "Đường",
            "Nước tương có lúa mì", "Hạt nêm chay"
        ],
        "cong_thuc": "Hầm củ cải và bắp ngọt, "
                     "thêm nấm và gia vị chay.",
        "nha_cung_cap": "Nông trại Xanh Đà Lạt",
        "xuat_xu": "Lâm Đồng",
        "chat_gay_di_ung": ["Đậu nành", "Lúa mì"],
        "do_cay": "0/5",
        "an_chay": True,
        "khau_vi": "Thanh ngọt"
    },

    "Ba chỉ bò": {
        "nguyen_lieu": ["150 g thịt ba chỉ bò"],
        "gia_vi": [],
        "cong_thuc": "Thái lát mỏng, bảo quản lạnh, "
                     "nấu chín trong nước lẩu.",
        "nha_cung_cap": "Thực phẩm An Tâm",
        "xuat_xu": "Australia",
        "chat_gay_di_ung": [],
        "an_chay": False
    },

    "Tôm tươi": {
        "nguyen_lieu": ["150 g tôm thẻ chân trắng"],
        "gia_vi": [],
        "cong_thuc": "Sơ chế, rửa sạch, bảo quản lạnh "
                     "và nấu chín trước khi ăn.",
        "nha_cung_cap": "Hải sản Biển Xanh",
        "xuat_xu": "Cà Mau",
        "chat_gay_di_ung": ["Giáp xác", "Tôm"],
        "an_chay": False
    },

    "Đậu hũ non": {
        "nguyen_lieu": [
            "Đậu nành", "Nước", "Chất đông tụ"
        ],
        "gia_vi": [],
        "cong_thuc": "Cắt thành miếng vừa ăn, "
                     "dùng để nhúng lẩu.",
        "nha_cung_cap": "Thực phẩm Thanh Mộc",
        "xuat_xu": "Việt Nam",
        "chat_gay_di_ung": ["Đậu nành"],
        "an_chay": True
    },

    "Rau lẩu tổng hợp": {
        "nguyen_lieu": [
            "Cải thảo", "Cải thìa",
            "Rau muống", "Tần ô"
        ],
        "gia_vi": [],
        "cong_thuc": "Sơ chế, rửa sạch và để ráo.",
        "nha_cung_cap": "Nông trại Xanh Đà Lạt",
        "xuat_xu": "Lâm Đồng",
        "chat_gay_di_ung": [],
        "an_chay": True
    },

    "Mì trứng": {
        "nguyen_lieu": [
            "Bột mì", "Trứng gà", "Nước", "Muối"
        ],
        "gia_vi": [],
        "cong_thuc": "Luộc chín hoặc nấu trong nước lẩu.",
        "nha_cung_cap": "Thực phẩm Minh Phát",
        "xuat_xu": "Việt Nam",
        "chat_gay_di_ung": ["Trứng", "Lúa mì"],
        "an_chay": False
    },

    "Trà tắc": {
        "nguyen_lieu": [
            "Trà đen", "Tắc", "Đường", "Nước đá"
        ],
        "gia_vi": [],
        "cong_thuc": "Ủ trà, thêm nước tắc, "
                     "đường và nước đá.",
        "nha_cung_cap": "Nông sản An Phú",
        "xuat_xu": "Việt Nam",
        "chat_gay_di_ung": [],
        "an_chay": True
    }
}

for ten, thong_tin in CHI_TIET_MON.items():
    if ten in MENU:
        MENU[ten].update(thong_tin)
        MENU[ten]["du_lieu"] = "Gia lap phuc vu do an"
        MENU[ten]["di_ung"] = (
            "Chất gây dị ứng theo công thức giả lập: "
            + (
                ", ".join(thong_tin["chat_gay_di_ung"])
                if thong_tin["chat_gay_di_ung"]
                else "Chưa ghi nhận trong công thức"
            )
            + ". Không loại trừ nguy cơ tiếp xúc chéo."
        )
IMAGE_DIR = Path(__file__).parent / "images"

IMAGES = {
    "Lẩu Thái chua cay": "Lẩu Thái chua cay.jpe",
    "Lẩu nấm thanh ngọt": "Lẩu nấm thanh ngọt.jpe",
    "Ba chỉ bò": "Ba chỉ bò.jpe",
    "Tôm tươi": "Tôm tươi.jpe",
    "Đậu hũ non": "Đậu hũ non.jpe",
    "Rau lẩu tổng hợp": "Rau lẩu tổng hợp.jpe",
    "Mì trứng": "Mì trứng.jpe",
    "Trà tắc": "Trà tắc.jpe"
}

GROUPS = list(dict.fromkeys(
    m["nhom"] for m in MENU.values()
))

def money(n):
    return f"{n:,}".replace(",", ".") + " đ"

with closing(sqlite3.connect(DB)) as db, db:
    db.execute("""
        CREATE TABLE IF NOT EXISTS don (
            id INTEGER PRIMARY KEY,
            ban INTEGER,
            chi_tiet TEXT,
            tong INTEGER,
            xong INTEGER DEFAULT 0
        )
    """)

# Thanh toán mô phỏng: mỗi đơn chỉ thuộc một hóa đơn.
with closing(sqlite3.connect(DB)) as db, db:
    db.execute("BEGIN IMMEDIATE")
    db.execute("CREATE TABLE IF NOT EXISTS thanh_toan (ma TEXT PRIMARY KEY, ban INTEGER, tong INTEGER, chi_tiet TEXT, luc TEXT)")
    if "ma_tt" not in {r[1] for r in db.execute("PRAGMA table_info(don)")}:
        db.execute("ALTER TABLE don ADD COLUMN ma_tt TEXT")

def unpaid(ban):
    with closing(sqlite3.connect(DB)) as db:
        return db.execute("SELECT id, chi_tiet, tong FROM don WHERE ban=? AND ma_tt IS NULL ORDER BY id", (ban,)).fetchall()

def simulate_payment(ban, expected):
    with closing(sqlite3.connect(DB)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        rows = db.execute("SELECT id, chi_tiet, tong FROM don WHERE ban=? AND ma_tt IS NULL ORDER BY id", (ban,)).fetchall()
        if not rows or rows != expected:
            return None
        ma = "DEMO-" + uuid.uuid4().hex[:12].upper()
        total = sum(r[2] for r in rows)
        detail = "\n".join(f"Đơn #{r[0]}: {r[1]} — {money(r[2])}" for r in rows)
        luc = datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).strftime("%Y-%m-%d %H:%M:%S")
        db.execute("INSERT INTO thanh_toan VALUES (?,?,?,?,?)", (ma, ban, total, detail, luc))
        db.executemany("UPDATE don SET ma_tt=? WHERE id=?", [(ma, r[0]) for r in rows])
        return ma

def staff_access():
    pin = os.getenv("STAFF_PIN", "")
    if not pin:
        st.warning("Chưa cấu hình STAFF_PIN trong Secrets của Streamlit.")
        return False
    if st.session_state.get("staff_ok"):
        if st.button("Đăng xuất nhân viên"):
            st.session_state.staff_ok = False
            st.rerun()
        return True
    with st.form("staff_login"):
        entered = st.text_input("Mật khẩu nhân viên", type="password")
        if st.form_submit_button("Đăng nhập"):
            if hmac.compare_digest(entered.encode(), pin.encode()):
                st.session_state.staff_ok = True
                st.rerun()
            else:
                st.error("Sai mật khẩu.")
    return False

st.markdown("""
<style>
.hero {
    background:
        linear-gradient(90deg, rgba(90,0,0,0.85), rgba(0,0,0,0.15)),
        url("https://raw.githubusercontent.com/duongphan0910-cell/lau-nha-minh/main/images/banner.jpe");
    background-size: cover;
    background-position: center;
    background-repeat: no-repeat;
    color: white;
    padding: 60px 35px;
    border-radius: 18px;
    min-height: 280px;
}
.hero h1 {
    color: white;
    font-size: 48px;
}
.dish {
    background: #f5e4cc;
    border-radius: 12px;
    text-align: center;
    font-size: 65px;
    padding: 20px;
}
</style>
<div class="hero">
    <small>HOT POT RESTAURANT</small>
    <h1>LẨU NHÀ MÌNH</h1>
    <p>Thưởng thức trọn vị - Gắn kết yêu thương</p>
</div>
""", unsafe_allow_html=True)

page = st.radio(
    "Chọn chức năng",
    ["Thực đơn", "Trợ lý AI", "Thanh toán", "Màn hình bếp", "Màn hình thu ngân"],
    horizontal=True
)

if page in ("Màn hình bếp", "Màn hình thu ngân") and not staff_access():
    st.stop()

if page in ("Thực đơn", "Trợ lý AI", "Thanh toán"):
    table = st.selectbox(
        "Bàn của bạn",
        range(1, 11),
        index=st.session_state.get("table_number", 1)-1
    )
    st.session_state.table_number = table
    cart = st.session_state.setdefault(
        f"cart_{table}", {}
    )

if page == "Thực đơn":
    group = st.radio(
        "Danh mục thực đơn",
        ["Tất cả"] + GROUPS,
        horizontal=True
    )

    listing, order = st.columns([3, 1])

    with listing:
        for g in GROUPS:
            if group not in ("Tất cả", g):
                continue

            st.subheader(g)
            items = [
                (n, m) for n, m in MENU.items()
                if m["nhom"] == g
            ]

            for start in range(0, len(items), 2):
                cells = st.columns(2)

                for cell, (name, m) in zip(
                    cells, items[start:start+2]
                ):
                    with cell.container(border=True):
                        image_path = IMAGE_DIR / IMAGES.get(name, "")

                        if image_path.is_file():
                            st.image(str(image_path), use_container_width=True)
                        else:
                            st.markdown(
                                f'<div class="dish">{m["icon"]}</div>',
                                unsafe_allow_html=True
                            )

                        st.markdown(f"### {name}")
                        st.caption(m["phan"])
                        st.write(m["mo_ta"])
                        st.markdown("**" + money(m["gia"]) + "**")
                        if st.button(
                            "＋ Thêm món",
                            key="add" + name
                        ):
                            cart[name] = cart.get(name, 0) + 1

    with order:
        st.subheader(f"Giỏ hàng - Bàn {table}")

        receipt = st.session_state.pop("receipt", None)
        if receipt:
            st.success(receipt)

        for name, qty in list(cart.items()):
            st.write(
                f"{qty} × {name} - "
                f"{money(qty * MENU[name]['gia'])}"
            )

            if st.button("Bớt 1 phần", key="less" + name):
                if qty == 1:
                    del cart[name]
                else:
                    cart[name] -= 1
                st.rerun()

        total = sum(
            q * MENU[n]["gia"]
            for n, q in cart.items()
        )

        if not cart:
            st.caption("Bạn chưa chọn món.")

        st.metric("Tổng tiền", money(total))

        if st.button(
            "Xác nhận gửi xuống bếp",
            type="primary",
            disabled=not cart
        ):
            detail = ", ".join(
                f"{q} × {n}" for n, q in cart.items()
            )

            with closing(sqlite3.connect(DB)) as db, db:
                oid = db.execute(
                    "INSERT INTO don (ban,chi_tiet,tong) VALUES (?,?,?)",
                    (table, detail, total)
                ).lastrowid

            cart.clear()
            st.session_state.receipt = (
                f"Đã gửi đơn #{oid} - Bàn {table} - {money(total)}"
            )
            st.rerun()

elif page == "Trợ lý AI":
    st.subheader("💬 Trợ lý thực đơn thông minh")
    st.caption(
        "Tư vấn món ăn, ngân sách, khẩu vị và dị ứng."
    )

    history = st.session_state.setdefault(
        f"chat_{table}", []
    )

    if st.button("Xóa cuộc trò chuyện"):
        history.clear()
        st.rerun()

    for role, msg in history:
        st.chat_message(role).write(msg)

    st.markdown("### Bạn muốn được tư vấn về điều gì?")
    st.caption("Chọn một câu hỏi bên dưới hoặc nhập câu hỏi của bạn.")
    che_do = st.radio(
        "Nguồn thông tin",
        ["Hỏi về quán", "Tra cứu Internet"],
        horizontal=True,
        key="nguon_tra_loi_ai",
    )

    search_html = st.session_state.get(f"web_suggestions_{table}")
    if che_do == "Tra cứu Internet" and search_html:
        import streamlit.components.v1 as components
        components.html(search_html, height=100, scrolling=True)

    goi_y = [
        "🍲 Hai người nên gọi những món gì?",
        "💰 Tư vấn thực đơn dưới 300.000 đồng",
        "⚠️ Tôi dị ứng tôm thì nên tránh món nào?",
        "🥬 Nhà hàng có những món chay nào?",
        "🌶️ Có những loại lẩu nào không cay?",
        "🚚 Thịt bò của nhà hàng nhập từ đâu?",
        "🧂 Nước lẩu có những nguyên liệu và gia vị gì?",
        "👨‍👩‍👧‍👦 Tư vấn thực đơn cho gia đình 4 người",
        "⏳ Bao lâu thì món ăn được phục vụ?",
        "🕐 Nhà hàng mở cửa đến mấy giờ?",
        "🍲 Có châm thêm nước lẩu miễn phí không?",
        "🥡 Có đóng gói thức ăn thừa mang về không?",
        "🎁 Hiện có chương trình khuyến mãi nào?",
        "💳 Có những phương thức thanh toán nào?",
        "🧾 Nhà hàng có xuất hóa đơn VAT không?",
        "💰 Thuế VAT là bao nhiêu phần trăm?",
        "📅 Lịch hoạt động của nhà hàng?",
        "📞 Làm thế nào để đặt bàn trước?",
        "👶 Có ghế dành cho em bé không?",
        "🍽️ Nhà hàng có những dịch vụ gì?",
        "🚬 Có khu vực hút thuốc không?",
        "💵 Nhà hàng có tính phụ thu không?",
        "🎂 Có dịch vụ tổ chức sinh nhật không?",
        "❄️ Có thể điều chỉnh nhiệt độ máy lạnh không?",
        "💎 Đăng ký thẻ thành viên như thế nào?"
    ]

    cau_hoi_goi_y = None
    cot = st.columns(2)

    for i, cau in enumerate(goi_y):
        with cot[i % 2]:
            if st.button(
                cau,
                key=f"goi_y_{i}",
                use_container_width=True
            ):
                cau_hoi_goi_y = cau

    st.divider()

    cau_hoi_tu_nhap = st.chat_input(
        "Hoặc nhập câu hỏi của bạn...",
        max_chars=1000
    )

    q = cau_hoi_goi_y or cau_hoi_tu_nhap

    if q:
        key = os.getenv("GEMINI_API_KEY")

        if not key:
            st.warning("Chưa kết nối khóa Gemini.")
        else:
            prompt = """
Bạn là trợ lý AI của nhà hàng Lẩu Nhà Mình.
Trả lời bằng tiếng Việt, lịch sự và dễ hiểu.

Chỉ sử dụng dữ liệu thực đơn và thông tin dịch vụ nhà hàng được cung cấp.

THÔNG TIN DỊCH VỤ NHÀ HÀNG GIẢ LẬP:

- Giờ hoạt động: 10:00 đến 23:00 hằng ngày.
- Thời gian nhận món cuối: 22:30.
- Hoạt động cả ngày lễ và cuối tuần.
- Thời gian phục vụ món dự kiến: 10-15 phút.
- Giờ cao điểm có thể phục vụ chậm hơn.
- Châm thêm nước lẩu miễn phí.
- Hỗ trợ đóng gói thức ăn thừa mang về miễn phí.
- Thanh toán bằng tiền mặt, mã QR và thẻ ngân hàng theo chính sách giả lập.
- Website có mục Thanh toán QR mô phỏng, không chuyển tiền thật. Sau khi mô phỏng thành công, thu ngân nhận thông báo; khách có thể đến quầy yêu cầu hóa đơn. AI không tự xác nhận giao dịch.
- Hỗ trợ xuất hóa đơn VAT theo yêu cầu.
- Thuế VAT theo quy định hiện hành.
- Không phụ thu trong điều kiện phục vụ thông thường.
- Khách có thể liên hệ nhân viên để đặt bàn trước.
- Có ghế dành cho trẻ em miễn phí.
- Có khu vực hút thuốc riêng bên ngoài nhà hàng.
- Hỗ trợ trang trí và hát chúc mừng sinh nhật.
- Ưu đãi sinh nhật giảm 10% hóa đơn.
- Nhiệt độ máy lạnh từ 24 đến 26 độ C.
- Khách có thể yêu cầu nhân viên điều chỉnh máy lạnh.
- Đăng ký thẻ thành viên miễn phí.
- Cứ 10.000 đồng thanh toán được tích 1 điểm.
- Thành viên được nhận ưu đãi theo chương trình.
- Chương trình khuyến mãi có thể thay đổi theo thời điểm.

Khi khách hỏi về các dịch vụ trên, hãy trả lời
dựa vào thông tin được cung cấp và ghi rõ đây
là chính sách giả lập phục vụ đồ án.

Nếu khách yêu cầu đặt bàn, thêm nước lẩu,
đóng gói thức ăn, lấy ghế trẻ em, điều chỉnh
máy lạnh hoặc xuất hóa đơn, hãy hướng dẫn
khách liên hệ nhân viên phục vụ.

Không tự ý xác nhận đã thực hiện yêu cầu
khi chưa có nhân viên tiếp nhận.
Không tự tạo chương trình khuyến mãi,
mức thuế hoặc chính sách ngoài dữ liệu.
Đây là cơ sở dữ liệu giả lập phục vụ đồ án.
Khi khách hỏi về xuất xứ hoặc nhà cung cấp,
hãy trả lời theo dữ liệu và ghi rõ là giả lập.

Có thể tư vấn chi tiết về nguyên liệu, gia vị,
công thức chế biến, nguồn cung ứng và khẩu vị.

Khi khách hỏi về dị ứng, đối chiếu với trường
chat_gay_di_ung của từng món ăn.
Giải thích thành phần nào có thể gây dị ứng.

Danh sách dị ứng trống không có nghĩa là món
ăn hoàn toàn an toàn cho người bị dị ứng.
Luôn lưu ý nguy cơ tiếp xúc chéo.

Khi khách ăn chay, đối chiếu trường an_chay.
Hỏi khách có sử dụng trứng hoặc sữa không
nếu cần làm rõ chế độ ăn.

Không tự tạo thông tin dinh dưỡng, chứng nhận
an toàn thực phẩm hoặc nguồn cung ngoài dữ liệu.Tư vấn món theo khẩu vị, số người và ngân sách.
Ghi rõ số lượng, giá từng món và tổng tiền.
Không tự tạo đơn hàng.

Khi khách hỏi về dị ứng, hãy hỏi khách dị ứng
với thành phần nào và muốn ăn món nào.

Nếu khách đã cung cấp thông tin dị ứng,
hãy nêu món liên quan, thành phần đã biết
và những thông tin cần nhân viên xác nhận.

Không suy đoán thành phần chưa được xác minh.
Không khẳng định món ăn hoàn toàn an toàn.
Lưu ý nguy cơ tiếp xúc chéo qua nước lẩu,
nồi, vá, khay và kẹp dùng chung.
Không nói đã liên hệ bếp khi chưa thực hiện.

Dữ liệu thực đơn:
""" + json.dumps(MENU, ensure_ascii=False)

            turns = history[-8:] + [("user", q)]

            contents = [
                {
                    "role": "model" if role == "assistant" else "user",
                    "parts": [{"text": msg}]
                }
                for role, msg in turns
            ]

            try:
                with st.spinner("AI đang tư vấn..."):
                    client = genai.Client(api_key=key)

                    if che_do == "Tra cứu Internet":
                        import re
                        from urllib.parse import urlencode
                        from urllib.request import Request, urlopen

                        tu_khoa = re.sub(
                            r"\s+(là ai|là gì|nghĩa là gì)\s*[?.!]*$",
                            "",
                            q.strip(),
                            flags=re.IGNORECASE,
                        ).strip(" ?!.")[:160]

                        params = urlencode({
                            "action": "query",
                            "generator": "search",
                            "gsrsearch": tu_khoa or q[:160],
                            "gsrnamespace": 0,
                            "gsrlimit": 1,
                            "prop": "extracts",
                            "exintro": 1,
                            "explaintext": 1,
                            "exchars": 900,
                            "format": "json",
                            "formatversion": 2,
                        })
                        request = Request(
                            "https://vi.wikipedia.org/w/api.php?" + params,
                            headers={
                                "User-Agent": (
                                    "LauNhaMinhDemo/1.0 "
                                    "(https://lau-nha-minh.streamlit.app/)"
                                )
                            },
                        )

                        try:
                            with urlopen(request, timeout=8) as response:
                                data = json.load(response)
                            pages = data.get("query", {}).get("pages", [])
                            page = pages[0] if pages else {}
                            excerpt = page.get("extract", "").strip()
                            if excerpt and page.get("pageid"):
                                link = f"https://vi.wikipedia.org/?curid={page['pageid']}"
                                answer = (
                                    f"**{page['title']}**\n\n{excerpt}\n\n"
                                    f"[Đọc bài trên Wikipedia tiếng Việt]({link})"
                                )
                            else:
                                answer = (
                                    "Mình chưa tìm được bài phù hợp. "
                                    "Bạn thử nhập ngắn gọn tên người hoặc chủ đề nhé."
                                )
                        except (OSError, ValueError):
                            answer = "Tạm thời chưa truy cập được Wikipedia. Bạn thử lại sau nhé."
                    else:
                        st.session_state.pop(f"web_suggestions_{table}", None)
    
                        answer = client.models.generate_content(
                            model=os.getenv(
                                "GEMINI_MODEL", "gemini-3.1-flash-lite"
                            ),
                            config={"system_instruction": prompt},
                            contents=contents,
                        ).text

                if answer:
                    history.extend([
                        ("user", q),
                        ("assistant", answer)
                    ])
                    st.rerun()
                else:
                    st.warning("Bạn vui lòng hỏi lại.")

            except Exception as exc:
                             st.error(f"Lỗi AI: biến {exc.name!r} chưa được khai báo." if isinstance(exc, NameError) else f"Lỗi AI: {getattr(exc, 'code', type(exc).__name__)}")

elif page == "Màn hình bếp":
    st.subheader("👨‍🍳 Màn hình quản lý đơn hàng")
    st.button("Làm mới danh sách")

    with closing(sqlite3.connect(DB)) as db:
        orders = db.execute(
            "SELECT id,ban,chi_tiet,tong FROM don "
            "WHERE xong=0 ORDER BY id"
        ).fetchall()

    if not orders:
        st.info("Chưa có đơn hàng đang chờ.")

    for oid, number, items, total in orders:
        with st.container(border=True):
            st.markdown(f"### Bàn {number} - Đơn #{oid}")
            st.write(items)
            st.write("Tổng tiền:", money(total))

            if st.button(
                "Đã hoàn thành",
                key=f"done{oid}"
            ):
                with closing(sqlite3.connect(DB)) as db, db:
                    db.execute(
                        "UPDATE don SET xong=1 WHERE id=?",
                        (oid,)
                    )
                st.rerun()


elif page == "Thanh toán":
    st.subheader(f"💳 Thanh toán tại bàn {table:02d}")
    st.info("CHẾ ĐỘ GIẢ LẬP — Không chuyển tiền thật. QR chỉ chứa thông tin mô phỏng.")
    if cart:
        st.warning("Giỏ hàng còn món chưa gửi bếp. Hãy gửi đơn trước khi thanh toán.")
    rows = unpaid(table)
    if rows:
        total = sum(r[2] for r in rows)
        for oid, detail, amount in rows:
            st.write(f"Đơn #{oid}: {detail} — {money(amount)}")
        st.metric("Tổng hóa đơn", money(total))
        # QR văn bản, không phải mã ngân hàng hay VietQR.
        payload = f"DEMO ONLY | LAU NHA MINH | BAN {table:02d} | {total} VND | DON " + ",".join(str(r[0]) for r in rows)
        buf = io.BytesIO()
        qrcode.make(payload).save(buf, format="PNG")
        st.image(buf.getvalue(), width=240, caption="QR mô phỏng — không dùng để chuyển tiền")
        if st.button("Mô phỏng chuyển khoản thành công", type="primary", disabled=bool(cart)):
            ma = simulate_payment(table, rows)
            if ma:
                st.session_state[f"paid_{table}"] = ma
                st.rerun()
            else:
                st.warning("Hóa đơn đã thay đổi hoặc đã được thanh toán. Vui lòng làm mới.")
    else:
        st.info("Không có đơn hàng chưa thanh toán.")
    ma = st.session_state.get(f"paid_{table}")
    if ma:
        with closing(sqlite3.connect(DB)) as db:
            paid = db.execute("SELECT tong, chi_tiet, luc FROM thanh_toan WHERE ma=? AND ban=?", (ma, table)).fetchone()
        if paid:
            st.success(f"Thanh toán giả lập thành công: {money(paid[0])}. Đã ghi nhận tại quầy thu ngân.")
            st.write("Mã giao dịch:", ma)
            st.caption("Nếu cần hóa đơn, vui lòng cung cấp mã giao dịch tại quầy thu ngân.")
            with st.expander("Xem biên nhận mô phỏng"):
                st.text(paid[1])
                st.write(paid[2])
                st.caption("Không phải hóa đơn VAT.")

elif page == "Màn hình thu ngân":
    st.subheader("🖥️ Quản lý thanh toán")
    st.caption("Giao dịch giả lập • Tự cập nhật mỗi 3 giây • Giờ Việt Nam")

    @st.fragment(run_every=3)
    def cashier():
        with closing(sqlite3.connect(DB)) as db:
            pending = dict(db.execute("SELECT ban, SUM(tong) FROM don WHERE ma_tt IS NULL GROUP BY ban"))
            payments = db.execute("SELECT ma, ban, tong, chi_tiet, luc FROM thanh_toan ORDER BY rowid DESC").fetchall()
        latest = payments[0] if payments else None
        a, b, c = st.columns(3)
        a.metric("Bàn chưa thanh toán", len(pending))
        b.metric("Giao dịch đã thanh toán", len(payments))
        c.metric("Tổng đã thu giả lập", money(sum(r[2] for r in payments)))
        if latest:
            st.success(f"🔔 Giao dịch mới nhất: Bàn {latest[1]:02d} đã thanh toán {money(latest[2])} — {latest[4]}")
            if st.session_state.get("last_notice") != latest[0]:
                st.toast(f"Bàn {latest[1]:02d} đã thanh toán (giả lập)", icon="🔔")
                st.session_state.last_notice = latest[0]
        last_by_table = {}
        for r in payments:
            last_by_table.setdefault(r[1], r)
        st.table([{"Bàn": f"{n:02d}", "Còn phải trả": money(pending.get(n, 0)), "Trạng thái": "Chưa thanh toán" if n in pending else "Đã thanh toán (lần gần nhất)" if n in last_by_table else "Chưa có đơn"} for n in range(1, 11)])
        st.markdown("### Lịch sử giao dịch và tra cứu hóa đơn")
        query = st.text_input("Tìm mã giao dịch hoặc số bàn", key="cashier_search").strip().upper()
        for ma, ban, total, detail, luc in payments:
            if query and query not in ma and query not in (str(ban), f"{ban:02d}"):
                continue
            with st.expander(f"Bàn {ban:02d} • {money(total)} • {luc} • {ma}"):
                st.text(detail)
                st.caption("Biên nhận giả lập — không phải hóa đơn VAT.")
                st.download_button("Tải biên nhận", f"LAU NHA MINH - GIA LAP\n{ma} | Ban {ban} | {luc}\n{detail}\nTong: {money(total)}", file_name=f"{ma}.txt", key=f"receipt_{ma}")
    cashier()
