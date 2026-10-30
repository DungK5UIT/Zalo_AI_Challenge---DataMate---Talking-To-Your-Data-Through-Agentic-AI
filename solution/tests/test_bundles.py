from datamate import helpers as H, semantic
from tests.test_semantic import README, _T


def test_readme_bundles_and_group_from_name():
    readme = ("## Quy ước\n- **Hàng theo bó**: Ống PVC Bình Minh D32 cây 4m, Ống PVC Bình Minh D50 cây 4m bán theo bó, "
              "1 bó = 10 cây; khách lấy nguyên bó thì sổ ghi số bó.\n")
    names = ["Ống PVC Bình Minh D32 cây 4m", "Ống PVC Bình Minh D50 cây 4m", "Xi măng Hà Tiên PCB40 bao 50kg"]
    assert H.readme_bundles(readme, names) == {(names[0], "bó"): 10.0, (names[1], "bó"): 10.0}
    assert H.readme_bundles("1 thùng = 24 lon (no product named)", names) == {}
    for name, g in [("Dây điện Cadivi CV 1.5 cuộn 100m", "điện"), ("Keo dán gạch Weber.tai fix xám 25kg", "hoàn thiện"),
                    ("Lưỡi cắt gạch 110mm Total", "dụng cụ"), ("Keo dán ống PVC Bình Minh 200g", "ống nước"),
                    ("Máy bơm nước Panasonic GP-129JXK 125W", "ống nước"), ("Nước khoáng Lavie 19L", "gas & nước"),
                    ("Đá 1x2", "cát đá"), ("Ngói Đồng Nai 22 viên/m2", "gạch"), ("Tôn lạnh Hoa Sen 0.4mm", "sắt thép"),
                    ("Chống thấm Kova CT-11A tường 20kg", "sơn"), ("Xi măng INSEE Power-S bao 50kg", "xi măng"),
                    ("Trà sữa trân châu", "trà sữa"), ("Matcha latte (M)", "trà"), ("Latte (L)", "cà phê"),
                    ("Giấy vệ sinh", None)]:
        assert H.group_from_name(name) == g, name


def test_lines_get_bundle_factor_and_groups_from_the_readme():
    readme = README + ("- **Giao hàng**: đơn có mặt hàng nhóm cát đá, gạch, sắt thép, xi măng thì được giao.\n"
                       "- **Hàng theo bó**: Ống PVC Bình Minh D32 cây 4m bán theo bó, 1 bó = 10 cây.\n")
    rows = [["HD1", "2025-01-02", "Hoàn thành", "Lan", "Ống PVC Bình Minh D32 cây 4m", 2, "bó", 100],
            ["HD2", "2025-01-03", "Hoàn thành", "Lan", "Xi măng Hà Tiên PCB40 bao 50kg", 5, "bao", 20],
            ["HD3", "2025-01-03", "Hoàn thành", "Lan", "Gạch ống 8x8x18 Tuynel", 100, "viên", 20]]
    S = semantic.build(_T(rows), readme)
    L = S["lines"]
    assert L.loc[L["unit"] == "bó", "qty_base"].tolist() == [20.0]
    assert L["group"].tolist() == ["ống nước", "xi măng", "gạch"] and S["status"]["group"].startswith("from product names")
    assert H.unit_factor(S["conversions"], "Ống PVC Bình Minh D32 cây 4m", "bó") == 10.0
