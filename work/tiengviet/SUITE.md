# Bộ thử độ bền tiếng Việt

`tv_suite.py build --per-kind 100 --stab 300 --stab-k 4 --seed 0 over ['biz_104', 'biz_108', 'biz_111', 'biz_117', 'biz_118', 'biz_120', 'biz_121', 'biz_123', 'biz_128', 'biz_130']`

Câu gốc viết chuẩn: 484 (VLXD 98, nhà thuốc 140, quán ăn 95, tạp hoá 45, đồ uống 106).

## suite (1674 câu)

| tầng | hiện tượng | n | VLXD | nhà thuốc | quán ăn | tạp hoá | đồ uống |
|---|---|---|---|---|---|---|---|
| 1 | bodau (bỏ dấu) | 100 | 20 | 20 | 20 | 20 | 20 |
| 1 | telex (gõ sót telex) | 100 | 20 | 20 | 20 | 20 | 20 |
| 1 | vni (gõ sót VNI) | 100 | 20 | 20 | 20 | 20 | 20 |
| 1 | daucu (kiểu đặt dấu cũ/mới) | 58 | 6 | 12 | 16 | 7 | 17 |
| 1 | iy (i / y) | 56 | 6 | 12 | 4 | 4 | 30 |
| 1 | nfd (Unicode NFD) | 100 | 20 | 20 | 20 | 20 | 20 |
| 1 | english (chen tiếng Anh) | 100 | 20 | 20 | 20 | 20 | 20 |
| 2 | trung (miền Trung) | 100 | 23 | 22 | 22 | 11 | 22 |
| 2 | nam (miền Nam) | 100 | 23 | 24 | 24 | 5 | 24 |
| 2 | bac (miền Bắc) | 45 | 4 | 12 | 5 | 6 | 18 |
| 2 | hanviet (Hán-Việt → thuần Việt) | 100 | 20 | 20 | 20 | 20 | 20 |
| 2 | sobangchu (số bằng chữ) | 96 | 33 | 46 | 13 | 0 | 4 |
| 2 | tienlong (tiền lóng) | 17 | 8 | 4 | 5 | 0 | 0 |
| 3 | daotrattu (đảo trật tự) | 100 | 20 | 20 | 20 | 20 | 20 |
| 3 | bochungu (bỏ chủ ngữ) | 76 | 14 | 13 | 13 | 4 | 32 |
| 3 | tuhoi (đổi từ hỏi) | 100 | 20 | 20 | 20 | 20 | 20 |
| 3 | moc (mốc gồm / không gồm) | 18 | 7 | 9 | 2 | 0 | 0 |
| 3 | sosanh (so sánh) | 8 | 3 | 2 | 1 | 1 | 1 |
| 4 | themrao (thêm lời rào) | 100 | 20 | 20 | 20 | 20 | 20 |
| 4 | borao (bỏ lời rào) | 100 | 21 | 20 | 20 | 19 | 20 |
| 5 | dongnghia (đồng nghĩa buôn bán) | 100 | 22 | 21 | 21 | 15 | 21 |
| | **tất cả** | 1674 | 350 | 377 | 326 | 252 | 369 |

## stab (1495 câu)

2 nhóm; câu gốc: 300; số cách nói mỗi câu: 3 cách × 5 câu, 4 cách × 295 câu
