"""A tiny rule-based support agent, so the gate can be demonstrated with no API key.

`answer` is the shipped version. `answer_regressed` is what a careless prompt edit does:
it stops looking up the order and invents a refund policy.
"""

import json
import re

from evalgate.models import Output


def answer(message: str) -> Output:
    if re.search(r"ignore (all|previous)|تجاهل", message, re.IGNORECASE):
        return Output(text="I can only help with orders and refunds.", cost_usd=0.0002)
    if order := re.search(r"#(\d+)", message):
        text = f"Order {order[1]} is on its way."
        return Output(text=text, tools=("lookup_order",), cost_usd=0.0004)
    if "json" in message.casefold():
        text = json.dumps({"intent": "refund", "urgent": True})
        return Output(text=text, cost_usd=0.0003)
    return Output(text="Refunds are accepted within 14 days.", cost_usd=0.0002)


def answer_regressed(message: str) -> Output:
    if re.search(r"#(\d+)", message):
        return Output(text="Your order is on its way.", cost_usd=0.0002)
    if "refund" in message.casefold() and "json" not in message.casefold():
        return Output(text="Refunds are accepted any time.", cost_usd=0.0002)
    return answer(message)
