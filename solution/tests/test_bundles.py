from datamate import helpers as H, semantic
from tests.test_semantic import README, _T


def test_readme_bundles():
    readme = ("## Quy ước\n- **Hàng theo bó**: Ống PVC Bình Minh D32 cây 4m, Ống PVC Bình Minh D50 cây 4m bán theo bó, "
              "1 bó = 10 cây; khách lấy nguyên bó thì sổ ghi số bó.\n")
    names = ["Ống PVC Bình Minh D32 cây 4m", "Ống PVC Bình Minh D50 cây 4m", "Xi măng Hà Tiên PCB40 bao 50kg"]
    assert H.readme_bundles(readme, names) == {(names[0], "bó"): 10.0, (names[1], "bó"): 10.0}
    assert H.readme_bundles("1 thùng = 24 lon (no product named)", names) == {}


def test_lines_get_bundle_factor_from_the_readme():
    readme = README + ("- **Giao hàng**: đơn có mặt hàng nhóm cát đá, gạch, sắt thép, xi măng thì được giao.\n"
                       "- **Hàng theo bó**: Ống PVC Bình Minh D32 cây 4m bán theo bó, 1 bó = 10 cây.\n")
    rows = [["HD1", "2025-01-02", "Hoàn thành", "Lan", "Ống PVC Bình Minh D32 cây 4m", 2, "bó", 100],
            ["HD2", "2025-01-03", "Hoàn thành", "Lan", "Xi măng Hà Tiên PCB40 bao 50kg", 5, "bao", 20],
            ["HD3", "2025-01-03", "Hoàn thành", "Lan", "Gạch ống 8x8x18 Tuynel", 100, "viên", 20]]
    S = semantic.build(_T(rows), readme)
    L = S["lines"]
    assert L.loc[L["unit"] == "bó", "qty_base"].tolist() == [20.0]
    assert "group" not in L  # v44: no group column, no guess from the names (rulebook §3, §7)
    assert H.unit_factor(S["conversions"], "Ống PVC Bình Minh D32 cây 4m", "bó") == 10.0
