"""Run small Workers AI tool-calling probes with synthetic data only.

Set GENIE_MODEL_PROVIDER is not needed for this script. It calls the explicitly
pinned Cloudflare model directly and never invokes a Twiggy commerce tool.
"""

from __future__ import annotations

import asyncio
import json
import sys
import time
from pathlib import Path

from httpx2 import AsyncClient, Timeout

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

from twiggy_genie.agent import _cloudflare_turn

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "search_restaurants",
            "description": "Find restaurants and dishes matching structured filters.",
            "parameters": {
                "type": "object",
                "properties": {
                    "city": {"type": "string"},
                    "diet": {"type": "string", "enum": ["veg", "jain", "eggetarian", "nonveg"]},
                },
                "required": ["city", "diet"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_menu",
            "description": "Retrieve a restaurant menu by its ID.",
            "parameters": {
                "type": "object",
                "properties": {"restaurant_id": {"type": "string"}},
                "required": ["restaurant_id"],
                "additionalProperties": False,
            },
        },
    },
]

CASES = [
    {
        "name": "structured restaurant search",
        "prompt": "Find vegetarian restaurants in Bengaluru.",
        "expected_tool": "search_restaurants",
    },
    {
        "name": "contextual menu lookup",
        "prompt": "Show the menu for synthetic restaurant R-SYNTH-001.",
        "expected_tool": "get_menu",
    },
]


async def main() -> int:
    all_passed = True
    async with AsyncClient(timeout=Timeout(30.0, read=120.0)) as client:
        for case in CASES:
            start = time.perf_counter()
            result = await _cloudflare_turn(
                client,
                [
                    {
                        "role": "system",
                        "content": "Use only the supplied synthetic Twiggy tools. Return a tool call for the request.",
                    },
                    {"role": "user", "content": case["prompt"]},
                ],
                TOOLS,
            )
            elapsed = time.perf_counter() - start
            calls = result.get("tool_calls", [])
            matched = [call for call in calls if call.get("function", {}).get("name") == case["expected_tool"]]
            all_passed = all_passed and bool(matched)
            print(
                json.dumps(
                    {
                        "case": case["name"],
                        "expected_tool": case["expected_tool"],
                        "tool_calls": calls,
                        "passed": bool(matched),
                        "latency_seconds": round(elapsed, 3),
                    },
                    ensure_ascii=False,
                )
            )
    return 0 if all_passed else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
