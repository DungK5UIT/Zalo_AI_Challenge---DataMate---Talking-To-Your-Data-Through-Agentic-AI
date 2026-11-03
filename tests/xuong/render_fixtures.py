"""IR fixtures for the renderer tests: every metric / aggregation / period kind / threshold op / group_by / filter field.
Hand-written; no competition question text."""
from tools.xuong.ir import IR, Period, Filter, Exclusion
from tools.xuong.render_vi import ShopCtx

AS_OF = "2026-06-15"
CTX = ShopCtx(occupation="tap_hoa",
              product_names={"P1": "Nước cam", "P2": "Bánh gạo", "P3": "Sting dâu 330ml"},
              product_units={"P1": "chai", "P2": "gói", "P3": "lon"},
              group_names={"G1": "Đồ uống", "G2": "Bánh kẹo"},
              channel_names={"online": "Online", "shop": "Tại quán"},
              payment_names={"cash": "tiền mặt", "transfer": "chuyển khoản", "cod": "COD"},
              staff_names={"NV01": "Minh", "NV02": "Lan Anh"},
              customer_names={"C1": "Chị Lan", "C2": "Anh Tuấn"},
              customer_group_names={"vip": "thân thiết", "le": "lẻ"},
              unit_names={"chai": "chai", "gói": "gói", "lon": "lon"})

M = Period("month", ("2025", "6"))
IRS = [
    # metrics × total
    IR("revenue", M),
    IR("order_count", Period("day", ("2026-04-05",))),
    IR("qty_base", Period("quarter", ("2026", "2")), filters=(Filter("product", ("P1",)),)),
    IR("qty_base", Period("year", ("2025",))),
    IR("qty_in_unit", Period("month_no_year", ("3",)), unit="chai"),
    IR("customer_count", Period("quarter_no_year", ("1",))),
    IR("avg_order_value", Period("last_n_days", ("7",))),
    IR("gross_profit", Period("tet", ("2026",))),
    IR("net_profit", Period("last_month")),
    IR("purchase_spend", Period("today")),
    IR("debt_at", Period("up_to", ("2026-05-31",))),
    IR("debt_at", Period("up_to")),
    IR("debt_added", Period("yesterday")),
    IR("debt_repaid", Period("this_week")),
    IR("cancel_rate", Period("last_week"), output_shape="percent"),
    IR("cancelled_count", M),
    IR("order_count", M, "count_where", group_by="customer", threshold_op="ge", threshold=3),
    IR("qty_base", M, "count_where", group_by="product", threshold_op="gt", threshold=20),
    IR("cancel_rate", M, filters=(Filter("channel", ("online",)),), output_shape="percent"),
    IR("revenue", Period("year_to_date")),
    IR("revenue", Period("range", ("2026-01-05", "2026-01-20"))),
    IR("revenue", Period("before_tet", ("2026",))),
    IR("revenue", Period("this_month")),
    # filters, every field
    IR("revenue", M, filters=(Filter("group", ("G1",)),)),
    IR("revenue", M, filters=(Filter("product_name", ("Sting dâu 330ml",)),)),
    IR("order_count", M, filters=(Filter("payment", ("cash", "transfer")),)),
    IR("revenue", M, filters=(Filter("staff", ("NV02",)),)),
    IR("order_count", M, filters=(Filter("customer", ("C1",)),)),
    IR("revenue", M, filters=(Filter("customer_group", ("vip",)),)),
    IR("revenue", M, filters=(Filter("shift", ("morning",)),)),
    IR("qty_base", M, filters=(Filter("base_unit", ("lon",)),)),
    IR("revenue", M, filters=(Filter("active_ingredient", ("Paracetamol",)),)),
    IR("revenue", M, filters=(Filter("group", ("G2",), "not_in"),)),
    IR("revenue", M, exclusions=(Exclusion(Filter("product", ("P3",))),)),
    # comparisons
    IR("revenue", Period("this_month"), "diff", comparison=Period("prev_month_same_days")),
    IR("revenue", Period("this_month"), "pct_change", comparison=Period("prev_month_same_days"), output_shape="percent"),
    IR("order_count", M, "diff", comparison=Period("month", ("2025", "5"))),
    IR("revenue", Period("tet", ("2026",)), "pct_change", comparison=Period("before_tet", ("2026",)), output_shape="percent"),
    # share
    IR("revenue", M, "share_percent", filters=(Filter("group", ("G1",)),), output_shape="percent"),
    IR("revenue", M, "share_percent", filters=(Filter("group", ("G1",)), Filter("channel", ("online",))),
       denominator_filters=(Filter("channel", ("online",)),), output_shape="percent"),
    IR("revenue", M, "share_percent", filters=(Filter("group", ("G1",)),), output_shape="percent",
       exclusions=(Exclusion(Filter("product", ("P1",)), "numerator"),)),
    IR("revenue", M, "share_percent", filters=(Filter("group", ("G1",)),), output_shape="percent",
       exclusions=(Exclusion(Filter("product", ("P1",)), "both"),)),
    # means
    IR("revenue", M, "mean_per", mean_per="order"),
    IR("revenue", M, "mean_per", mean_per="day"),
    IR("revenue", M, "mean_per", mean_per="customer"),
    # count_where, every op
    IR("revenue", M, "count_where", group_by="order", threshold_op="gt", threshold=270000),
    IR("revenue", M, "count_where", group_by="order", threshold_op="ge", threshold=270000),
    IR("revenue", M, "count_where", group_by="order", threshold_op="lt", threshold=1200000),
    IR("revenue", M, "count_where", group_by="order", threshold_op="le", threshold=2000000),
    IR("revenue", M, "count_where", group_by="order", threshold_op="eq", threshold=50000),
    IR("qty_base", M, "count_where", group_by="order", threshold_op="ge", threshold=10),
    IR("gross_profit", M, "count_where", group_by="order", threshold_op="gt", threshold=345678),
    # ranking
    IR("qty_base", M, "argmax", group_by="product", output_shape="string"),
    IR("revenue", M, "argmax", group_by="customer", output_shape="string"),
    IR("revenue", M, "argmax", group_by="staff", output_shape="string"),
    IR("revenue", M, "argmax", group_by="day", output_shape="date"),
    IR("order_count", M, "argmax", group_by="day", output_shape="date"),
    IR("gross_profit", M, "argmax", group_by="product", output_shape="string"),
    IR("qty_base", M, "topk", group_by="product", k=3, output_shape="list_ordered"),
    IR("revenue", M, "topk", group_by="customer", k=5, output_shape="list_ordered"),
    IR("order_count", M, "topk", group_by="staff", k=2, output_shape="list_ordered"),
    IR("revenue", M, "topk", group_by="day", k=3, output_shape="list_ordered"),
    IR("qty_base", M, "topk", group_by="product", k=3, output_shape="list_ordered", filters=(Filter("group", ("G1",)),)),
]
