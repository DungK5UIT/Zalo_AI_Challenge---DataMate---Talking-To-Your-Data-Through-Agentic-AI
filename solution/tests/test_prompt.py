from datamate import prompt


def test_plan_block_is_optional_and_keeps_the_rulebook_last():
    rb = "## 1. Đơn hàng\n| a | b |"
    base = prompt.system_prompt(rb)
    assert "level: order | line" not in base and base.endswith(rb)
    planned = prompt.system_prompt(rb, plan=True)
    assert "level: order | line" in planned and planned.endswith(rb)
    assert planned.index("Start the code block with the decisions") < planned.index("# RULEBOOK (this split)")
