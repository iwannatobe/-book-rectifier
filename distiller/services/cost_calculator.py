"""API 费用估算
提供两套入口，避免预估和实付口径不一致：
- estimate_by_chars(): 提炼前用字符数粗估（用于 UI 显示）
- compute_by_tokens(): 提炼后用 API 真实 token 计算（用于最终对账）
"""


class CostCalculator:
    """API 费用估算器"""

    # DeepSeek V4 定价（美元/百万token）
    PRICING = {
        "deepseek-v4-flash": {"input": 0.14, "output": 0.28},
        "deepseek-v4-pro":   {"input": 0.435, "output": 0.87},
    }

    # 中文约 1.5 token/字（粗估，用于提炼前的 UI 预估）
    ZH_TOKENS_PER_CHAR = 1.5

    # 美元 → 人民币的粗略汇率（仅用于显示）
    USD_TO_CNY = 7.2

    @classmethod
    def estimate_by_chars(
        cls, model: str, total_input_chars: int, total_output_chars: int
    ) -> float:
        """按字符数粗估，UI 启动提炼前展示"""
        input_tokens = int(total_input_chars * cls.ZH_TOKENS_PER_CHAR)
        output_tokens = int(total_output_chars * cls.ZH_TOKENS_PER_CHAR)
        return cls.compute_by_tokens(model, input_tokens, output_tokens)

    @classmethod
    def compute_by_tokens(cls, model: str, input_tokens: int, output_tokens: int) -> float:
        """按 API 真实 token 数计算，提炼后对账用"""
        pricing = cls.PRICING.get(model, cls.PRICING["deepseek-v4-flash"])
        cost = (
            input_tokens * pricing["input"]
            + output_tokens * pricing["output"]
        ) / 1_000_000
        return round(cost, 4)

    @classmethod
    def format_cost(cls, cost_usd: float) -> str:
        """格式化费用显示（折算成人民币）"""
        cny = cost_usd * cls.USD_TO_CNY
        if cny < 0.01:
            return "不到一分钱"
        elif cny < 1:
            return f"约{cny * 100:.1f}分钱"
        else:
            return f"约{cny:.2f}元"
