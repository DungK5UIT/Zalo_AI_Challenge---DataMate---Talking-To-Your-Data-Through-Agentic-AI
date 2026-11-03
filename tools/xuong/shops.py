"""P2 shop generator: an occupation spec + seed -> a clean event ledger (ledger.Ledger) and meta.

Occupation knowledge comes from the trade handbook (work/bao_cao/2026-11-02_so_tay_nghe_ban_nhap1.html,
section "Theo ngành"), the train rulebook (§1, §4, §5, §8, §10) and the style of the train READMEs. No public
test material is read or reproduced here (see SOURCES.md, "Nguồn P2"). Every ledger is deterministic in
(occupation, seed, months, scale) and passes invariants.require.
"""
from calendar import monthrange
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
import random
import unicodedata

from .invariants import require
from .periods import day as _day
from .ledger import (Ledger, Product, SaleCreated, LineAdded, SaleCancelled, ReturnRecorded,
                     PaymentReceived, DebtSettled, StockReceived, ExpenseRecorded)

FIRST_DAY = date(2025, 1, 1)   # generated data lives in 2025-01-01 .. 2026-09-30
LAST_DAY = date(2026, 9, 30)
SCALES = {"small": 0.4, "medium": 1.0, "large": 3.0}   # multiplier on the occupation's orders per day


@dataclass(frozen=True)
class Item:
    """One catalogue entry. `conversions` maps a big unit to base units (§10); `price` is per base unit."""
    name: str
    group: str
    base_unit: str
    price: int
    conversions: dict = field(default_factory=dict)
    fee: bool = False
    active_ingredient: str = ""


@dataclass(frozen=True)
class Occupation:
    name: str                     # Vietnamese, as in the handbook
    slug: str
    seen_in_train: bool
    items: tuple
    channels: tuple               # (name, weight)
    payments: tuple               # (name, weight); "Ghi nợ" = credit sale, "COD" = cash on delivery
    records_cost: bool            # line cost written on the sales book (§5) -> purchases are generated
    records_purchases: bool       # the shop keeps a purchase book (§5)
    records_expenses: bool        # the shop keeps an expense book (§5)
    customer_mode: str            # "ids" (customer codes), "names" (names only, §3), "none" (walk-ins only)
    has_staff: bool
    records_hour: bool            # False -> every timestamp is T00:00:00 (no shift questions)
    orders_per_day: float         # medium scale
    seasonality: dict = field(default_factory=dict)   # month -> demand multiplier
    return_rate: float = 0.01
    cancel_rate: float = 0.01
    credit_rate: float = 0.0      # share of orders sold on credit when "Ghi nợ" is a payment method
    cost_ratio: float = 0.7       # purchase price / selling price
    regular_share: float = 0.5    # share of orders by a pool customer (the rest are walk-ins)
    shipping_fee: int = 0         # per online order, added to the order total (§4: total includes shipping)
    lines_per_order: tuple = (1, 3)
    qty_range: tuple = (1, 3)
    opening_hours: tuple = (7, 21)
    customer_groups: tuple = ()
    notes: str = ""


def _items(rows):
    return tuple(Item(*r) for r in rows)


TET = {1: 1.4, 2: 1.3}  # Tết falls in late January / February in 2025 and 2026 (calendar.csv)

OCCUPATIONS = [
    Occupation("Tạp hoá", "tap_hoa", True, _items([
        ("Coca Cola 330ml", "Nước giải khát", "lon", 10000, {"lốc": 6, "thùng": 24}),
        ("Mì Hảo Hảo tôm chua cay", "Mì gói", "gói", 4000, {"thùng": 30}),
        ("Nước mắm Nam Ngư 750ml", "Gia vị", "chai", 38000, {"thùng": 12}),
        ("Dầu ăn Tường An 1L", "Gia vị", "chai", 48000, {"thùng": 12}),
        ("Gạo ST25", "Gạo", "kg", 25000, {"bao": 5}),
        ("Trứng gà so", "Thực phẩm tươi", "quả", 4000, {"vỉ": 10}),
        ("Bột giặt OMO 3kg", "Hoá phẩm", "gói", 150000, {"thùng": 4}),
        ("Sữa tươi Vinamilk 180ml", "Sữa", "hộp", 8000, {"lốc": 4, "thùng": 48}),
        ("Đường Biên Hoà 1kg", "Gia vị", "gói", 25000, {"thùng": 12}),
        ("Bia Tiger 330ml", "Bia", "lon", 17000, {"thùng": 24}),
        ("Xà bông Lifebuoy 90g", "Hoá phẩm", "cục", 12000, {"lốc": 6}),
        ("Kem đánh răng P/S 180g", "Hoá phẩm", "hộp", 35000),
    ]), (("Tại cửa hàng", 1),), (("Tiền mặt", 6), ("Chuyển khoản", 2), ("Ghi nợ", 2)),
        True, True, True, "ids", False, True, 12, TET, 0.01, 0.01, 0.15, 0.8, 0.5, 0, (1, 4), (1, 4)),
    Occupation("Cà phê, trà sữa", "ca_phe", True, _items([
        ("Cà phê đen (M)", "Cà phê", "ly", 25000), ("Cà phê đen (L)", "Cà phê", "ly", 31000),
        ("Cà phê sữa (M)", "Cà phê", "ly", 29000), ("Cà phê sữa (L)", "Cà phê", "ly", 35000),
        ("Bạc xỉu (M)", "Cà phê", "ly", 32000), ("Trà đào cam sả (M)", "Trà", "ly", 39000),
        ("Trà đào cam sả (L)", "Trà", "ly", 45000), ("Trà sữa trân châu (M)", "Trà sữa", "ly", 42000),
        ("Trà sữa trân châu (L)", "Trà sữa", "ly", 49000), ("Matcha latte (M)", "Trà", "ly", 45000),
        ("Nước ép cam (M)", "Nước ép", "ly", 39000), ("Topping Trân châu đen", "Topping", "phần", 7000),
    ]), (("Tại quán", 5), ("Mang đi", 3), ("GrabFood", 2), ("ShopeeFood", 1)),
        (("Tiền mặt", 5), ("Chuyển khoản", 3), ("Ví điện tử", 2)),
        False, False, True, "none", True, True, 40, {6: 1.15, 7: 1.15}, 0.005, 0.03, 0.0, 0.4, 0.0, 15000, (1, 3), (1, 2),
        (6, 22)),
    Occupation("Quán ăn", "quan_an", True, _items([
        ("Cơm tấm sườn", "Cơm", "phần", 45000), ("Cơm gà xối mỡ", "Cơm", "phần", 50000),
        ("Phở bò", "Phở", "tô", 50000), ("Bún bò Huế", "Bún", "tô", 50000),
        ("Hủ tiếu Nam Vang", "Hủ tiếu", "tô", 45000), ("Bánh mì ốp la", "Bánh mì", "phần", 25000),
        ("Trà đá", "Nước uống", "ly", 3000), ("Nước ngọt lon", "Nước uống", "lon", 15000),
        ("Phí phục vụ", "Phí", "lần", 10000, {}, True),
    ]), (("Tại quán", 6), ("Mang về", 3), ("GrabFood", 1)), (("Tiền mặt", 6), ("Chuyển khoản", 3), ("Ghi nợ", 1)),
        False, False, True, "names", False, True, 35, {}, 0.005, 0.02, 0.1, 0.45, 0.35, 0, (1, 4), (1, 3), (6, 21)),
    Occupation("Tiệm bánh", "tiem_banh", False, _items([
        ("Bánh mì baguette", "Bánh mì", "cái", 15000), ("Bánh croissant", "Bánh ngọt", "cái", 25000, {"hộp": 6}),
        ("Bánh su kem", "Bánh ngọt", "cái", 12000, {"hộp": 10}), ("Bánh bông lan trứng muối", "Bánh ngọt", "cái", 35000),
        ("Bánh kem sinh nhật 20cm", "Bánh kem", "cái", 350000), ("Bánh tiramisu", "Bánh ngọt", "cái", 45000, {"hộp": 6}),
        ("Bánh cookie bơ", "Bánh khô", "gói", 55000), ("Bánh trung thu thập cẩm", "Bánh trung thu", "cái", 75000, {"hộp": 4}),
        ("Donut", "Bánh ngọt", "cái", 20000, {"hộp": 6}),
    ]), (("Tại tiệm", 7), ("Online", 3)), (("Tiền mặt", 5), ("Chuyển khoản", 5)),
        False, False, True, "names", False, True, 20, {9: 1.5, 8: 1.2}, 0.01, 0.03, 0.0, 0.5, 0.4, 20000, (1, 3), (1, 6)),
    Occupation("Nhà thuốc", "nha_thuoc", True, _items([
        ("Paracetamol 500mg", "Thuốc giảm đau", "viên", 1000, {"vỉ": 10, "hộp": 100}, False, "Paracetamol"),
        ("Amoxicillin 500mg", "Kháng sinh", "viên", 2500, {"vỉ": 10, "hộp": 100}, False, "Amoxicillin"),
        ("Vitamin C 500mg", "Vitamin", "viên", 1500, {"hộp": 100}, False, "Acid ascorbic"),
        ("Panadol Extra", "Thuốc giảm đau", "viên", 2000, {"vỉ": 12, "hộp": 180}, False, "Paracetamol + Caffeine"),
        ("Berberin 100mg", "Tiêu hoá", "viên", 500, {"lọ": 100}, False, "Berberin"),
        ("Oresol", "Tiêu hoá", "gói", 4000, {"hộp": 20}, False, ""),
        ("Khẩu trang y tế 4 lớp", "Vật tư y tế", "cái", 1500, {"hộp": 50}, False, ""),
        ("Nước muối sinh lý 500ml", "Vật tư y tế", "chai", 12000, {"thùng": 24}, False, "Natri clorid"),
        ("Thuốc ho Prospan 100ml", "Hô hấp", "chai", 85000, {}, False, "Cao lá thường xuân"),
        ("Băng cá nhân Urgo", "Vật tư y tế", "miếng", 1000, {"hộp": 100}, False, ""),
    ]), (("Tại quầy", 1),), (("Tiền mặt", 7), ("Chuyển khoản", 3)),
        True, True, True, "ids", True, True, 30, {}, 0.01, 0.005, 0.0, 0.7, 0.4, 0, (1, 3), (1, 10), (7, 22)),
    Occupation("Vật liệu xây dựng", "vlxd", True, _items([
        ("Xi măng Hà Tiên PCB40", "Xi măng", "bao", 90000), ("Cát xây", "Cát đá", "m3", 350000),
        ("Đá 1x2", "Cát đá", "m3", 420000), ("Gạch ống 8x8x18", "Gạch", "viên", 1500, {"thiên": 1000}),
        ("Sắt phi 10 Pomina", "Sắt thép", "cây", 110000), ("Thép phi 6 cuộn", "Sắt thép", "kg", 17000),
        ("Ống nhựa PVC D32", "Ống nước", "cây", 45000, {"bó": 10}), ("Tôn lạnh 4 dem", "Tôn", "m", 95000),
        ("Sơn Dulux 18L", "Sơn", "thùng", 2400000), ("Dây điện Cadivi 2x2.5", "Điện", "cuộn", 1300000),
        ("Gạch men 60x60", "Gạch", "viên", 65000, {"thùng": 4}),
    ]), (("Tại cửa hàng", 1),), (("Tiền mặt", 3), ("Chuyển khoản", 3), ("Ghi nợ", 4)),
        True, True, False, "names", False, False, 6, {}, 0.02, 0.01, 0.4, 0.85, 0.6, 0, (1, 4), (1, 20)),
    Occupation("Điện thoại, điện máy", "dien_thoai", True, _items([
        ("iPhone 15 128GB", "Điện thoại", "cái", 19900000), ("Samsung Galaxy A55 128GB", "Điện thoại", "cái", 9500000),
        ("Xiaomi Redmi Note 13 128GB", "Điện thoại", "cái", 4800000), ("Oppo A58 128GB", "Điện thoại", "cái", 4500000),
        ("Tai nghe Bluetooth Baseus", "Phụ kiện", "cái", 350000), ("Củ sạc 20W Anker", "Phụ kiện", "cái", 290000),
        ("Cáp Type-C 1m", "Phụ kiện", "cái", 80000), ("Ốp lưng silicon", "Phụ kiện", "cái", 60000),
        ("Kính cường lực", "Phụ kiện", "cái", 50000), ("Pin dự phòng 10000mAh", "Phụ kiện", "cái", 450000),
    ]), (("Tại cửa hàng", 7), ("Online", 3)), (("Tiền mặt", 4), ("Chuyển khoản", 5), ("Quẹt thẻ", 1)),
        True, True, True, "ids", True, True, 8, TET, 0.02, 0.02, 0.0, 0.85, 0.5, 30000, (1, 3), (1, 2)),
    Occupation("Sửa xe", "sua_xe", True, _items([
        ("Vá ruột", "Dịch vụ", "lần", 20000), ("Thay nhớt Castrol 0.8L", "Nhớt", "chai", 95000),
        ("Thay bugi NGK", "Phụ tùng", "cái", 60000), ("Thay ruột xe", "Phụ tùng", "cái", 70000),
        ("Thay vỏ xe Michelin", "Phụ tùng", "cái", 450000), ("Rửa xe", "Dịch vụ", "lần", 30000),
        ("Thay bóng đèn", "Phụ tùng", "cái", 40000), ("Thay dây thắng", "Phụ tùng", "cái", 50000),
        ("Thay nhông sên dĩa", "Phụ tùng", "bộ", 350000), ("Bình ắc quy GS", "Phụ tùng", "cái", 280000),
    ]), (("Tại tiệm", 1),), (("Tiền mặt", 7), ("Chuyển khoản", 2), ("Ghi nợ", 1)),
        False, False, True, "names", True, True, 15, {}, 0.0, 0.01, 0.1, 0.6, 0.4, 0, (1, 3), (1, 2)),
    Occupation("Thời trang online", "thoi_trang", True, _items([
        ("Áo thun cotton unisex", "Áo", "cái", 120000), ("Áo sơ mi nữ", "Áo", "cái", 220000),
        ("Quần jean nam", "Quần", "cái", 350000), ("Váy hoa nhí", "Váy", "cái", 260000),
        ("Áo khoác dù", "Áo", "cái", 300000), ("Chân váy xếp ly", "Váy", "cái", 180000),
        ("Đầm maxi", "Váy", "cái", 390000), ("Set đồ bộ nữ", "Đồ bộ", "bộ", 250000),
        ("Túi tote canvas", "Phụ kiện", "cái", 90000), ("Nón lưỡi trai", "Phụ kiện", "cái", 85000),
    ]), (("Shopee", 4), ("TikTok Shop", 3), ("Facebook", 2), ("Tại shop", 1)),
        (("COD", 5), ("Chuyển khoản", 4), ("Ví ShopeePay", 1)),
        True, True, True, "names", False, True, 25, {11: 1.3, 12: 1.3}, 0.08, 0.06, 0.0, 0.5, 0.3, 25000, (1, 3), (1, 2)),
    Occupation("Mỹ phẩm", "my_pham", False, _items([
        ("Sữa rửa mặt Cetaphil 500ml", "Chăm sóc da", "chai", 320000), ("Kem chống nắng Anessa 60ml", "Chăm sóc da", "tuýp", 480000),
        ("Son Black Rouge A series", "Trang điểm", "cây", 150000), ("Serum Vitamin C Klairs", "Chăm sóc da", "chai", 390000),
        ("Nước tẩy trang Garnier 400ml", "Chăm sóc da", "chai", 180000), ("Mặt nạ giấy Mediheal", "Chăm sóc da", "miếng", 25000, {"hộp": 10}),
        ("Kem dưỡng Laneige", "Chăm sóc da", "hũ", 650000), ("Toner Klairs", "Chăm sóc da", "chai", 360000),
        ("Phấn nước Clio", "Trang điểm", "hộp", 420000), ("Dầu gội Tsubaki 490ml", "Chăm sóc tóc", "chai", 210000),
    ]), (("Tại shop", 4), ("Shopee", 4), ("Facebook", 2)), (("Tiền mặt", 3), ("Chuyển khoản", 4), ("COD", 3)),
        True, True, False, "ids", False, True, 10, {3: 1.3, 10: 1.3}, 0.03, 0.03, 0.0, 0.6, 0.5, 20000, (1, 3), (1, 2)),
    Occupation("Spa, salon", "spa_salon", False, _items([
        ("Cắt tóc nam", "Tóc", "lượt", 70000), ("Cắt tóc nữ", "Tóc", "lượt", 120000),
        ("Uốn tóc", "Tóc", "lượt", 600000), ("Nhuộm tóc", "Tóc", "lượt", 500000),
        ("Gội đầu dưỡng sinh", "Tóc", "lượt", 90000), ("Làm nail gel", "Nail", "lượt", 200000),
        ("Massage body 60 phút", "Spa", "lượt", 350000), ("Chăm sóc da mặt cơ bản", "Spa", "lượt", 300000),
        ("Wax lông", "Spa", "lượt", 150000), ("Dầu gội Tsubaki 490ml", "Sản phẩm", "chai", 210000),
    ]), (("Tại tiệm", 1),), (("Tiền mặt", 6), ("Chuyển khoản", 4)),
        False, False, True, "names", True, True, 12, {1: 1.3}, 0.0, 0.02, 0.0, 0.6, 0.5, 0, (1, 2), (1, 1), (8, 21)),
    Occupation("Phòng khám thú y", "thu_y", False, _items([
        ("Khám tổng quát", "Khám", "lượt", 100000), ("Tiêm vắc xin 5 bệnh", "Tiêm phòng", "mũi", 180000),
        ("Tiêm vắc xin dại", "Tiêm phòng", "mũi", 120000), ("Tẩy giun", "Điều trị", "lần", 60000),
        ("Tắm sấy chó mèo", "Grooming", "lượt", 150000), ("Cắt móng", "Grooming", "lượt", 30000),
        ("Thức ăn Royal Canin 2kg", "Thức ăn", "gói", 320000), ("Pate Whiskas 85g", "Thức ăn", "gói", 15000, {"thùng": 24}),
        ("Thuốc nhỏ gáy Frontline", "Thuốc", "ống", 120000, {"hộp": 3}), ("Cát vệ sinh 10L", "Vật dụng", "bao", 110000),
    ]), (("Tại phòng khám", 1),), (("Tiền mặt", 5), ("Chuyển khoản", 5)),
        False, False, True, "ids", True, True, 10, {}, 0.0, 0.02, 0.0, 0.6, 0.7, 0, (1, 3), (1, 2), (8, 20)),
    Occupation("Nông sản, phân bón", "phan_bon", False, _items([
        ("Phân NPK 20-20-15 Đầu Trâu", "Phân bón", "kg", 18000, {"bao": 50}), ("Phân urê Phú Mỹ", "Phân bón", "kg", 12000, {"bao": 50}),
        ("Phân DAP Đình Vũ", "Phân bón", "kg", 20000, {"bao": 50}), ("Phân kali Canada", "Phân bón", "kg", 15000, {"bao": 50}),
        ("Thuốc trừ sâu Regent 800WG", "Thuốc BVTV", "gói", 25000), ("Thuốc trừ cỏ Gramoxone 1L", "Thuốc BVTV", "chai", 110000, {"thùng": 12}),
        ("Hạt giống lúa OM5451", "Hạt giống", "kg", 16000, {"bao": 20}), ("Vôi nông nghiệp", "Phân bón", "kg", 3000, {"bao": 20}),
        ("Phân bón lá Đầu Trâu 501", "Phân bón", "chai", 35000), ("Bạt phủ nông nghiệp", "Vật tư", "m", 12000),
    ]), (("Tại đại lý", 1),), (("Tiền mặt", 3), ("Chuyển khoản", 2), ("Ghi nợ", 5)),
        True, True, False, "names", False, False, 5, {5: 1.4, 6: 1.4, 11: 1.3, 12: 1.3}, 0.01, 0.01, 0.5, 0.85, 0.7, 0, (1, 3), (1, 10)),
    Occupation("Gas, nước bình", "gas_nuoc", False, _items([
        ("Gas Petrolimex 12kg", "Gas", "bình", 420000), ("Gas Saigon Petro 12kg", "Gas", "bình", 410000),
        ("Gas công nghiệp 45kg", "Gas", "bình", 1500000), ("Nước bình Lavie 19L", "Nước", "bình", 60000),
        ("Nước bình Vĩnh Hảo 20L", "Nước", "bình", 45000), ("Nước đá cây", "Nước đá", "cây", 25000),
        ("Nước đá viên 5kg", "Nước đá", "bao", 15000), ("Bếp gas đôi Rinnai", "Thiết bị", "cái", 1200000),
        ("Bộ dây gas và van", "Thiết bị", "bộ", 150000), ("Nước suối Aquafina 500ml", "Nước", "chai", 6000, {"thùng": 24}),
    ]), (("Giao tận nhà", 7), ("Tại cửa hàng", 3)), (("Tiền mặt", 6), ("Chuyển khoản", 2), ("Ghi nợ", 2)),
        True, True, True, "ids", True, True, 15, {6: 1.2, 7: 1.2}, 0.005, 0.02, 0.2, 0.8, 0.7, 0, (1, 2), (1, 3)),
    Occupation("Hoa, quà", "hoa_qua", False, _items([
        ("Hoa hồng đỏ Đà Lạt", "Hoa cành", "bông", 12000, {"bó": 10}), ("Hoa hướng dương", "Hoa cành", "bông", 20000, {"bó": 5}),
        ("Hoa cúc mẫu đơn", "Hoa cành", "bông", 8000, {"bó": 10}), ("Hoa ly vàng", "Hoa cành", "cành", 35000),
        ("Hoa baby trắng", "Hoa cành", "bó", 60000), ("Bó hoa hồng mix", "Bó hoa", "bó", 350000),
        ("Giỏ hoa chúc mừng", "Giỏ hoa", "giỏ", 650000), ("Lan hồ điệp 3 cành", "Hoa chậu", "chậu", 900000),
        ("Gấu bông 40cm", "Quà tặng", "con", 180000), ("Thiệp chúc mừng", "Quà tặng", "cái", 15000),
    ]), (("Tại shop", 4), ("Online", 3), ("Facebook", 3)), (("Tiền mặt", 4), ("Chuyển khoản", 4), ("COD", 2)),
        True, True, True, "names", False, True, 10, {2: 1.6, 3: 1.8, 10: 1.6, 11: 1.4, 1: 1.3}, 0.02, 0.04, 0.0, 0.55, 0.3, 25000, (1, 3), (1, 3)),
    Occupation("Văn phòng phẩm", "vpp", False, _items([
        ("Vở Campus 200 trang", "Tập vở", "cuốn", 18000, {"lố": 12}), ("Bút bi Thiên Long TL-027", "Bút viết", "cây", 5000, {"hộp": 20}),
        ("Giấy A4 Double A 70gsm", "Giấy", "ram", 85000, {"thùng": 5}), ("Bút chì 2B Staedtler", "Bút viết", "cây", 7000, {"hộp": 12}),
        ("Thước kẻ 30cm", "Dụng cụ", "cái", 8000), ("Hồ dán UHU", "Dụng cụ", "lọ", 15000, {"hộp": 12}),
        ("Giấy note 3x3", "Giấy", "tập", 12000), ("Bìa còng 7cm", "Bìa hồ sơ", "cái", 45000),
        ("Băng keo trong 5cm", "Dụng cụ", "cuộn", 10000, {"cây": 6}), ("Máy tính Casio FX-580VN X", "Thiết bị", "cái", 650000),
        ("Sách giáo khoa Toán 6", "Sách", "cuốn", 28000),
    ]), (("Tại cửa hàng", 7), ("Sỉ trường học", 3)), (("Tiền mặt", 6), ("Chuyển khoản", 2), ("Ghi nợ", 2)),
        True, True, True, "ids", False, True, 15, {8: 1.8, 9: 1.5}, 0.01, 0.01, 0.15, 0.7, 0.4, 0, (1, 4), (1, 10), (7, 21),
        ("lẻ", "sỉ")),
    Occupation("Tiệm vàng", "tiem_vang", False, _items([
        ("Vàng miếng SJC 9999", "Vàng miếng", "chỉ", 9000000, {"lượng": 10}), ("Nhẫn trơn 9999", "Vàng 9999", "chỉ", 8900000),
        ("Dây chuyền vàng 18K", "Vàng 18K", "chỉ", 6500000), ("Lắc tay vàng 18K", "Vàng 18K", "chỉ", 6400000),
        ("Bông tai vàng 18K", "Vàng 18K", "đôi", 3200000), ("Nhẫn cưới 18K", "Vàng 18K", "đôi", 7800000),
        ("Nhẫn bạc 925", "Bạc", "cái", 350000), ("Dây chuyền bạc 925", "Bạc", "cái", 650000),
        ("Mặt dây Phật ngọc", "Đá quý", "cái", 1500000), ("Lắc chân bạc 925", "Bạc", "cái", 450000),
    ]), (("Tại tiệm", 1),), (("Tiền mặt", 5), ("Chuyển khoản", 5)),
        True, True, False, "names", False, True, 3, {1: 1.5, 2: 1.4, 10: 1.2}, 0.01, 0.005, 0.0, 0.93, 0.3, 0, (1, 2), (1, 2), (8, 19)),
    Occupation("Nhà nghỉ, homestay", "nha_nghi", False, _items([
        ("Phòng đơn 1 đêm", "Phòng", "đêm", 250000), ("Phòng đôi 1 đêm", "Phòng", "đêm", 350000),
        ("Phòng gia đình 1 đêm", "Phòng", "đêm", 550000), ("Phòng theo giờ 2h", "Phòng", "lượt", 120000),
        ("Giặt ủi", "Dịch vụ", "kg", 25000), ("Nước suối Aquafina 500ml", "Đồ uống", "chai", 10000, {"thùng": 24}),
        ("Mì ly Modern", "Đồ ăn", "ly", 15000, {"thùng": 24}), ("Bia Tiger 330ml", "Đồ uống", "lon", 25000, {"thùng": 24}),
        ("Thuê xe máy 1 ngày", "Dịch vụ", "ngày", 150000), ("Đưa đón sân bay", "Dịch vụ", "chuyến", 300000),
    ]), (("Tại quầy", 5), ("Booking", 3), ("Agoda", 2)), (("Tiền mặt", 4), ("Chuyển khoản", 4), ("Quẹt thẻ", 2)),
        False, False, True, "names", True, True, 8, {6: 1.5, 7: 1.5, 1: 1.2}, 0.0, 0.05, 0.0, 0.6, 0.3, 0, (1, 3), (1, 3), (0, 23)),
    Occupation("Gym, lớp học", "gym_lop_hoc", False, _items([
        ("Gói tập 1 tháng", "Gói tập", "gói", 500000), ("Gói tập 3 tháng", "Gói tập", "gói", 1300000),
        ("Gói tập 1 năm", "Gói tập", "gói", 4500000), ("Buổi PT 1-1", "Huấn luyện", "buổi", 300000),
        ("Lớp yoga tháng", "Lớp học", "gói", 700000), ("Nước điện giải Revive", "Đồ uống", "chai", 12000, {"thùng": 24}),
        ("Whey protein 1kg", "Thực phẩm bổ sung", "hộp", 850000), ("Khăn tập", "Phụ kiện", "cái", 50000),
        ("Găng tay tập", "Phụ kiện", "đôi", 120000), ("Khoá học bơi 10 buổi", "Lớp học", "khoá", 2500000),
    ]), (("Tại phòng tập", 8), ("Online", 2)), (("Tiền mặt", 4), ("Chuyển khoản", 6)),
        False, False, True, "ids", True, True, 6, {1: 1.4, 6: 1.2}, 0.0, 0.02, 0.0, 0.6, 0.8, 0, (1, 2), (1, 2), (5, 22)),
    Occupation("Cho thuê", "cho_thue", False, _items([
        ("Thuê xe máy Wave 1 ngày", "Xe máy", "ngày", 120000), ("Thuê xe máy Vision 1 ngày", "Xe máy", "ngày", 150000),
        ("Thuê ô tô 4 chỗ 1 ngày", "Ô tô", "ngày", 800000), ("Thuê lều cắm trại", "Đồ cắm trại", "ngày", 100000),
        ("Thuê loa kéo", "Thiết bị", "ngày", 150000), ("Thuê bàn ghế sự kiện", "Sự kiện", "bộ", 40000),
        ("Thuê áo dài", "Trang phục", "bộ", 200000), ("Thuê máy chiếu", "Thiết bị", "ngày", 250000),
        ("Thuê xe đạp", "Xe đạp", "giờ", 20000), ("Thuê ghế dù sự kiện", "Sự kiện", "bộ", 60000),
    ]), (("Tại cửa hàng", 5), ("Zalo", 3), ("Facebook", 2)), (("Tiền mặt", 5), ("Chuyển khoản", 5)),
        False, False, True, "names", False, True, 6, {4: 1.3, 6: 1.3, 7: 1.3}, 0.0, 0.05, 0.0, 0.5, 0.3, 0, (1, 2), (1, 4)),
    Occupation("Xưởng gia công", "xuong_gia_cong", False, _items([
        ("May áo thun gia công", "May", "cái", 35000, {"kiện": 100}), ("May quần short gia công", "May", "cái", 40000, {"kiện": 100}),
        ("In lụa logo", "In ấn", "cái", 8000), ("Thêu logo", "In ấn", "cái", 12000),
        ("Cắt laser mica", "Cơ khí", "m2", 250000), ("Gia công khung sắt", "Cơ khí", "kg", 35000),
        ("Hàn cửa sắt", "Cơ khí", "bộ", 1800000), ("Sơn tĩnh điện", "Cơ khí", "m2", 120000),
        ("Tiện chi tiết CNC", "Cơ khí", "cái", 45000), ("Đóng gói bao bì", "Bao bì", "thùng", 15000, {"kiện": 10}),
    ]), (("Trực tiếp", 6), ("Qua Zalo", 4)), (("Chuyển khoản", 5), ("Tiền mặt", 2), ("Ghi nợ", 3)),
        False, False, True, "ids", False, False, 2, {}, 0.02, 0.02, 0.5, 0.6, 0.9, 0, (1, 2), (10, 200), (7, 18), ("công ty", "lẻ")),
    Occupation("Giao hàng", "giao_hang", False, _items([
        ("Giao nội thành dưới 3km", "Giao nội thành", "chuyến", 20000), ("Giao nội thành 3-7km", "Giao nội thành", "chuyến", 30000),
        ("Giao ngoại thành", "Giao ngoại thành", "chuyến", 50000), ("Giao hàng cồng kềnh", "Giao đặc biệt", "chuyến", 80000),
        ("Giao hoả tốc", "Giao đặc biệt", "chuyến", 45000), ("Giao liên tỉnh", "Giao liên tỉnh", "kg", 15000),
        ("Phí thu hộ COD", "Dịch vụ thêm", "chuyến", 5000), ("Đóng gói thùng carton", "Dịch vụ thêm", "thùng", 10000),
        ("Giao thực phẩm tươi", "Giao đặc biệt", "chuyến", 35000), ("Giao nhiều điểm", "Giao đặc biệt", "điểm", 15000),
    ]), (("App", 5), ("Zalo", 3), ("Điện thoại", 2)), (("Tiền mặt", 4), ("Chuyển khoản", 3), ("Ghi nợ", 3)),
        False, False, True, "ids", True, True, 30, {}, 0.0, 0.05, 0.3, 0.6, 0.7, 0, (1, 2), (1, 5), (6, 22)),
]
BY_NAME = {o.name: o for o in OCCUPATIONS}
BY_SLUG = {o.slug: o for o in OCCUPATIONS}

SURNAMES = ["Nguyễn", "Trần", "Lê", "Phạm", "Hoàng", "Huỳnh", "Phan", "Vũ", "Võ", "Đặng", "Bùi", "Đỗ", "Hồ", "Đinh", "Dương", "Lý"]  # no word of helpers.name_key's regional list (e.g. "Ngô")
MIDDLES = ["Văn", "Thị", "Minh", "Thanh", "Hữu", "Ngọc", "Thu", "Quốc", "Anh", "Kim"]
GIVENS = ["An", "Bình", "Cường", "Dũng", "Hà", "Hạnh", "Hùng", "Lan", "Linh", "Mai", "Nam", "Nga", "Phúc", "Quân", "Sơn", "Thảo",
          "Trang", "Tuấn", "Vy", "Yến", "Hải", "Khoa", "Loan", "Nhung"]
NICKNAMES = ["Cô Ba", "Chị Hoa", "Anh Tư", "Dì Sáu", "Chú Bảy", "Cô Năm", "Anh Hùng xe ôm", "Chị Lan bán rau", "Bác Tám", "Cô Út"]
SUPPLIERS = ["Cty Hoàng Bình", "Đại lý Minh Phát", "Cty TNHH Thiên An", "Kho sỉ Tân Bình", "NPP Phúc Long"]
EXPENSE_KINDS = [("Tiền thuê mặt bằng", 1, 8000000), ("Tiền điện", 10, 1500000), ("Tiền nước", 10, 300000),
                 ("Lương nhân viên", 28, 6000000), ("Internet", 15, 250000)]
EXTRA_EXPENSES = ["Sửa máy lạnh", "Mua túi ni lông", "Thay bóng đèn", "Phí vệ sinh", "Mua giấy in hoá đơn"]

STATUS_HAND = {"done": "Hoàn thành", "shipping": "Đang giao", "returned": "Trả hàng", "cancelled": "Huỷ"}


def money_str(value):
    """Integer VND as a decimal string (rulebook §9: money is whole đồng; half up)."""
    return str(int(Decimal(str(value)).quantize(Decimal(1), rounding=ROUND_HALF_UP)))


def name_id(name):
    """Identity of a customer in a names-only book (§3: spellings of one name are one customer): lowercase,
    diacritics and spaces removed. Equals datamate's name_key(...).replace(" ", "") for plain person names."""
    s = unicodedata.normalize("NFD", name.lower().replace("đ", "d"))
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    return "".join(ch for ch in s if ch.isalnum())


def _pick(rng, weighted):
    names = [n for n, _ in weighted]
    weights = [w for _, w in weighted]
    return rng.choices(names, weights=weights, k=1)[0]


def _months(start_month, n):
    y, m = start_month
    for _ in range(n):
        yield y, m
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def _customers(rng, occ, scale):
    """A stable pool of regular customers: (id, display name, group). Names-only books identify them by name."""
    n = {"small": 15, "medium": 40, "large": 100}[scale]
    seen, out = set(), []
    while len(out) < n:
        if occ.customer_mode == "names" and rng.random() < 0.25:
            name = rng.choice(NICKNAMES)
        else:
            name = f"{rng.choice(SURNAMES)} {rng.choice(MIDDLES)} {rng.choice(GIVENS)}"
        key = name_id(name)
        if key in seen:
            continue
        seen.add(key)
        cid = f"KH{len(out) + 1:03d}" if occ.customer_mode == "ids" else key
        group = rng.choice(occ.customer_groups) if occ.customer_groups else ""
        out.append((cid, name, group))
    return out


def _hour(rng, occ):
    if not occ.records_hour:
        return 0, 0, 0
    lo, hi = occ.opening_hours
    hour = int(min(hi, max(lo, rng.gauss((lo + hi) / 2, (hi - lo) / 4))))
    return hour, rng.randrange(60), rng.randrange(60)


class _Stock:
    """Running weighted lot cost per product so line cost = ledger.weighted_cost without an O(n²) rescan (§5)."""

    def __init__(self):
        self.qty, self.amount = {}, {}

    def receive(self, product, qty, amount):
        self.qty[product] = self.qty.get(product, Decimal(0)) + Decimal(qty)
        self.amount[product] = self.amount.get(product, Decimal(0)) + Decimal(amount)

    def cost(self, product):
        return self.amount[product] / self.qty[product]


def generate_shop(occupation, seed, months=None, scale=None):
    """Deterministic ledger for one shop. Returns (Ledger, meta)."""
    occ = occupation if isinstance(occupation, Occupation) else BY_NAME.get(occupation) or BY_SLUG.get(occupation)
    if occ is None:
        raise KeyError(f"unknown occupation: {occupation}")
    rng = random.Random(f"{occ.slug}|{seed}")
    months = months or rng.randint(3, 12)
    scale = scale or rng.choice(["small", "medium", "large"])
    all_months = list(_months((FIRST_DAY.year, FIRST_DAY.month), 21))   # 2025-01 .. 2026-09
    first = rng.randint(0, len(all_months) - months)
    span = all_months[first:first + months]
    start = date(span[0][0], span[0][1], 1)
    end = date(span[-1][0], span[-1][1], monthrange(*span[-1])[1])

    products = [Product(f"SP{i + 1:03d}", it.name, it.base_unit, it.group,
                        {u: str(f) for u, f in it.conversions.items()}, it.fee, it.active_ingredient)
                for i, it in enumerate(occ.items)]
    prices = {p.id: _shop_price(rng, it.price) for p, it in zip(products, occ.items)}
    staff = [f"NV{i + 1:02d}" for i in range(rng.randint(2, 4))] if occ.has_staff else []
    pool = _customers(rng, occ, scale) if occ.customer_mode != "none" else []
    events, stock, counters = [], _Stock(), {"S": 0, "L": 0, "N": 0, "NL": 0, "PAY": 0, "E": 0, "R": 0, "C": 0}

    def nid(kind):
        counters[kind] += 1
        return f"{kind}{counters[kind]:06d}"

    opd = occ.orders_per_day * SCALES[scale]
    if occ.records_cost:  # §5 weighted lot cost needs a received lot before every sale: opening slip first
        _purchase_slip(rng, occ, products, prices, stock, events, nid, start, opening=True, demand=opd * 31 * months)
    later_payments, returns = [], []
    for (y, m) in span:
        month_start = date(y, m, 1)
        if occ.records_cost and month_start != start:
            _purchase_slip(rng, occ, products, prices, stock, events, nid, month_start, demand=opd * 31)
        if occ.records_expenses:
            _expenses(rng, events, nid, y, m)
        for d in range(1, monthrange(y, m)[1] + 1):
            day = date(y, m, d)
            base = opd * occ.seasonality.get(m, 1.0) * (1.2 if day.weekday() >= 5 else 1.0)
            n = max(0, int(rng.gauss(base, max(0.5, base ** 0.5)) + 0.5))
            for clock in sorted(_hour(rng, occ) for _ in range(n)):   # order codes grow with the time of day
                _sale(rng, occ, products, prices, stock, events, nid, day, clock, pool, staff, end, later_payments, returns)
    # Payments, settlements and returns are dated after the sale; the book is kept in time order.
    tail = sorted(later_payments + returns, key=lambda e: e.ts)
    events.extend(tail)
    recorded = {"sales", "product", "base_unit", "payment", "channel"}
    if occ.records_cost:
        recorded.add("cost")
    if occ.records_purchases:
        recorded.add("purchases")
    if occ.records_expenses:
        recorded.add("expenses")
    if occ.customer_mode != "none":
        recorded.add("customer")
    if occ.customer_groups:
        recorded.add("customer_group")
    if occ.has_staff:
        recorded.add("staff")
    if occ.records_hour:
        recorded.add("shift")
    if any(p.group for p in products):
        recorded.add("group")
    if any(p.active_ingredient for p in products):
        recorded.add("active_ingredient")
    if len(occ.channels) == 1:
        recorded.discard("channel")      # a one-channel shop writes no channel column
    if any(w for n, w in occ.payments if n == "Ghi nợ") or any(n == "COD" for n, _ in occ.payments):
        recorded.add("payments")
    sales = [e for e in events if isinstance(e, SaleCreated)]
    # §7 "khoảng ngày có dữ liệu của shop": the shop's data range is its first to last order day (what the README states and
    # what a reader of the book can see); a quiet last day must not make "yesterday" answerable for the oracle only
    start, end = min(_day(e.ts) for e in sales), max(_day(e.ts) for e in sales)
    book = Ledger(products, events, start.isoformat(), end.isoformat(), recorded)
    require(book)
    meta = {"occupation": occ.name, "slug": occ.slug, "seen_in_train": occ.seen_in_train, "seed": seed,
            "months": months, "scale": scale, "n_orders": len(sales), "n_products": len(products),
            "n_lines": sum(isinstance(e, LineAdded) for e in events),
            "has_cost": occ.records_cost, "has_purchases": occ.records_purchases, "has_expenses": occ.records_expenses,
            "customer_mode": occ.customer_mode, "has_customers_ids": occ.customer_mode == "ids",
            "has_staff": occ.has_staff, "records_hour": occ.records_hour, "staff": staff,
            "customers": [(c, n, g) for c, n, g in pool], "prices": prices,
            "channels": [n for n, _ in occ.channels], "payments": [n for n, _ in occ.payments],
            "coverage_start": start.isoformat(), "coverage_end": end.isoformat(), "recorded": sorted(recorded)}
    return book, meta


def _shop_price(rng, listed):
    """Each shop prices a product within ±10 % of the handbook price, rounded to 500 đ."""
    v = listed * rng.uniform(0.9, 1.1)
    step = 500 if listed < 100000 else 1000 if listed < 1000000 else 10000
    return int(max(step, round(v / step) * step))


def _purchase_slip(rng, occ, products, prices, stock, events, nid, day, opening=False, demand=0.0):
    """§5: one multi-line slip; every line carries the same ts and purchase_total (invariants). Quantities are
    multiples of the biggest unit when the product has one. Opening slips are ordinary slips ("nhập đầu kỳ")."""
    purchase_id = f"PN{nid('N')[1:]}"
    ts = f"{day.isoformat()}T00:00:00"
    chosen = [p for p in products if not p.fee and (opening or rng.random() < 0.7)]
    lines = []
    for p in chosen:
        factor = max([int(Decimal(v)) for v in p.conversions.values()] or [1])
        per_line_demand = demand * (sum(occ.qty_range) / 2) / max(1, len(products))
        packs = max(1, int(per_line_demand * (1.6 if opening else 1.1) / factor + 1))
        qty_base = packs * factor
        unit_cost = int(round(prices[p.id] * occ.cost_ratio * rng.uniform(0.95, 1.05) / 100.0) * 100)
        lines.append((p, qty_base, qty_base * unit_cost))
    total = sum(a for _, _, a in lines)
    for p, qty_base, amount in lines:
        events.append(StockReceived(nid("NL"), purchase_id, ts, p.id, str(qty_base), str(amount), str(total),
                                    lot=f"{purchase_id}-{p.id}"))
        stock.receive(p.id, qty_base, amount)
    return purchase_id


def _expenses(rng, events, nid, y, m):
    """§5: the expense book of a month: fixed items on their usual day plus a few one-off repairs/purchases."""
    last = monthrange(y, m)[1]
    for name, d, amount in EXPENSE_KINDS:
        events.append(ExpenseRecorded(nid("E"), f"{date(y, m, min(d, last)).isoformat()}T00:00:00",
                                      str(int(amount * rng.uniform(0.8, 1.2) // 1000 * 1000))))
    for _ in range(rng.randint(0, 3)):
        events.append(ExpenseRecorded(nid("E"), f"{date(y, m, rng.randint(1, last)).isoformat()}T00:00:00",
                                      str(rng.randint(5, 80) * 10000)))


def _sale(rng, occ, products, prices, stock, events, nid, day, clock, pool, staff, end, later_payments, returns):
    h, mi, s = clock
    ts = datetime(day.year, day.month, day.day, h, mi, s).isoformat()
    channel = _pick(rng, occ.channels)
    # §4: a credit sale is written "Ghi nợ"; its share is the trade's credit habit, the rest use the other methods
    credit = any(n == "Ghi nợ" for n, _ in occ.payments) and rng.random() < occ.credit_rate
    payment = "Ghi nợ" if credit else _pick(rng, [(n, w) for n, w in occ.payments if n != "Ghi nợ"])
    online = channel not in {c for c, _ in occ.channels[:1]} and occ.shipping_fee and channel not in {"Mang đi", "Mang về"}
    marketplace = channel in {"Shopee", "TikTok Shop", "Lazada", "GrabFood", "ShopeeFood", "Booking", "Agoda"}
    cod = payment == "COD"
    customer, customer_name, group = None, "", ""
    if pool and rng.random() < occ.regular_share:
        # a few regulars carry most repeat purchases: triangular weights over the pool
        idx = min(len(pool) - 1, int(rng.triangular(0, len(pool), 0)))
        customer, customer_name, group = pool[idx]
    n_lines = rng.randint(*occ.lines_per_order)
    chosen = rng.sample(products, min(n_lines, len(products)))
    fee = [p for p in products if p.fee]
    if fee and rng.random() < 0.3 and fee[0] not in chosen:
        chosen.append(fee[0])
    sale_id = nid("S").replace("S", "DH", 1)
    lines, total = [], Decimal(0)
    for p in chosen:
        if p.fee:
            qty, unit, factor = 1, p.base_unit, 1
        else:
            qty = rng.randint(*occ.qty_range)
            unit, factor = p.base_unit, 1
            if p.conversions and rng.random() < 0.2:   # §10: lines sold in a big unit
                unit = rng.choice(sorted(p.conversions))
                factor = int(Decimal(p.conversions[unit]))
                qty = rng.randint(1, 2)
        amount = Decimal(qty) * factor * prices[p.id]
        cost = None
        if occ.records_cost:   # §5: cost per sold unit (same unit as the unit price), weighted lot cost at sale time
            cost = money_str(stock.cost(p.id) * factor)
        lines.append(LineAdded(nid("L"), sale_id, p.id, str(qty), unit, money_str(amount), cost))
        total += amount
    shipping = Decimal(occ.shipping_fee) if online else Decimal(0)
    total += shipping   # §4: the order total is what the customer must pay, shipping included
    status = "done"
    if online and (end - day).days <= 2 and rng.random() < 0.5:
        status = "shipping"
    sale = SaleCreated(sale_id, ts, money_str(total), customer, customer_name, group, channel, payment,
                       rng.choice(staff) if staff else "", status, credit, marketplace, cod)
    events.append(sale)
    events.extend(lines)
    r = rng.random()
    if r < occ.cancel_rate:
        events.append(SaleCancelled(nid("C"), sale_id, ts))
        return
    if r < occ.cancel_rate + occ.return_rate:
        # §1: a partial return still marks the whole order; the slip may be dated after as-of (preamble)
        back = day + timedelta(days=rng.randint(0, 20))
        returns.append(ReturnRecorded(nid("R"), sale_id, f"{back.isoformat()}T00:00:00",
                                      "partial" if rng.random() < 0.6 else "full"))
    if cod or marketplace:
        paid_day = min(end, day + timedelta(days=rng.randint(1, 4)))
        later_payments.append(PaymentReceived(nid("PAY"), sale_id, f"{paid_day.isoformat()}T00:00:00", money_str(total)))
    elif credit:
        # §4: part may be paid at purchase; the rest is settled later (or stays open at the end of the data)
        paid_now = Decimal(0)
        if rng.random() < 0.4:
            paid_now = (total * Decimal(rng.choice(["0.3", "0.5"])) // 1000) * 1000
            events.append(PaymentReceived(nid("PAY"), sale_id, ts, money_str(paid_now)))
        rest = total - paid_now
        if rest > 0 and rng.random() < 0.7:
            settle = day + timedelta(days=rng.randint(3, 90))
            if settle <= end:
                later_payments.append(DebtSettled(nid("PAY"), sale_id, f"{settle.isoformat()}T{h:02d}:{mi:02d}:00", money_str(rest)))
    else:
        events.append(PaymentReceived(nid("PAY"), sale_id, ts, money_str(total)))
