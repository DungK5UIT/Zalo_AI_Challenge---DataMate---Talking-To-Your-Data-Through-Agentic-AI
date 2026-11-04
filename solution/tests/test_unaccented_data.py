"""v44 item 6: data, README and header patterns that only read accented text also read text typed without accents."""
import pandas as pd

from datamate import roles
from datamate.loader import _convert
from datamate.parse import to_date, to_num


def test_money_and_dates_typed_without_accents():
    assert to_num("50.000 dong") == 50000 and to_num("50000d") == 50000 and to_num("1.500đ") == 1500
    assert to_date("1 thang 7 2025") == pd.Timestamp("2025-07-01") == to_date("1 tháng 7 2025")


def test_unaccented_headers_keep_codes_as_text_and_find_dates():
    df = pd.DataFrame({"Ma KH": ["0101", "0102", "0103"], "SDT": ["0901234567", "0912345678", "0987654321"],
                       "Han su dung": ["01/02/2026", "15/03/2026", "30/04/2026"], "Mat hang": ["a", "b", "c"]})
    out = _convert(df, None)
    assert out["Ma KH"].tolist() == ["0101", "0102", "0103"] and out["SDT"].iloc[0] == "0901234567"
    assert pd.api.types.is_datetime64_any_dtype(out["Han su dung"])
    assert out["Mat hang"].tolist() == ["a", "b", "c"]  # "Mat" is not "Mã"


def test_readme_sections_without_accents():
    readme = "## Cot trong `ban_hang.csv`\n- **Ngay**: ngay ban\n\nCac dong cung **STT** la mot don.\n"
    assert roles.readme_columns(readme) == {"ban_hang.csv": {"Ngay": "ngay ban"}}
    assert roles.readme_columns(readme.replace("Cot", "Cột")) == {"ban_hang.csv": {"Ngay": "ngay ban"}}
