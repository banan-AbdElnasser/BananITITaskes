#!/usr/bin/env python3
"""
chat_token_tracker.py
=====================

Week 03 - Gen-AI Tools for Developers

A Python application that:
  1. Connects to the OpenAI Chat Completions API
  2. Submits prompts and retrieves generated responses
  3. Automatically tracks input (prompt) and output (completion) tokens
  4. Calculates total token usage across a session
  5. Estimates API cost in real time from the selected model's pricing
  6. Produces structured usage reports (console + CSV + JSON) for
     monitoring, analysis and cost optimisation

Usage examples
--------------
    # Interactive multi-turn chat (type 'exit' to finish and see the report)
    python chat_token_tracker.py --interactive

    # One or more prompts from the command line
    python chat_token_tracker.py -p "Explain recursion simply" -p "Give 3 examples"

    # A file with one prompt per line, using a different model and a budget
    python chat_token_tracker.py --file prompts.txt --model gpt-5.4 --budget 0.05

    # Offline demo (no API key, no cost): simulates responses and estimates tokens
    python chat_token_tracker.py --mock -p "Hello" -p "What is an API?"

Requirements
------------
    pip install openai            # required for real API calls
    pip install tiktoken          # optional, better token estimates in --mock mode

API key (never hard-code it, never commit it):
    Copy .env.example to .env and put your key in it:
        OPENAI_API_KEY=sk-...
    .env is listed in .gitignore, so it is never pushed to the repository.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
from dataclasses import dataclass, field, asdict
from datetime import datetime
from pathlib import Path

# ---------------------------------------------------------------------------
# 0. LOAD SECRETS FROM .env  (keeps the API key out of code and out of git)
# ---------------------------------------------------------------------------
def load_env_file(path: str | Path | None = None) -> bool:
    """Load KEY=VALUE lines from a .env file into os.environ.

    Looks next to this script first, then in the current folder.
    Uses python-dotenv if installed, otherwise a small built-in parser.
    Variables that are already set in the environment are not overwritten.
    """
    candidates = [Path(path)] if path else [Path(__file__).resolve().parent / ".env",
                                             Path.cwd() / ".env"]
    env_path = next((p for p in candidates if p.is_file()), None)
    if env_path is None:
        return False
    try:
        from dotenv import load_dotenv
        load_dotenv(env_path, override=False)
        return True
    except ImportError:
        pass
    for raw in env_path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[len("export "):]
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        os.environ.setdefault(key, value)
    return True


# ---------------------------------------------------------------------------
# 1. MODEL PRICING  (USD per 1 million tokens, standard processing)
#    Source: https://openai.com/api/pricing/  (checked December 2026)
#    Prices change - update this table or pass --pricing my_prices.json
# ---------------------------------------------------------------------------
PRICING: dict[str, dict[str, float]] = {
    "gpt-5.5":      {"input": 5.00, "cached_input": 0.50,  "output": 30.00},
    "gpt-5.4":      {"input": 2.50, "cached_input": 0.25,  "output": 15.00},
    "gpt-5.4-mini": {"input": 0.75, "cached_input": 0.075, "output": 4.50},
}
DEFAULT_MODEL = "gpt-5.4-mini"
TOKENS_PER_UNIT = 1_000_000


def load_custom_pricing(path: str) -> None:
    """Merge prices from a JSON file, e.g. {"my-model": {"input": 1, "output": 2}}."""
    with open(path, encoding="utf-8") as f:
        custom = json.load(f)
    for model, prices in custom.items():
        prices.setdefault("cached_input", prices["input"])
        PRICING[model] = prices


def calculate_cost(model: str, input_tokens: int, output_tokens: int,
                   cached_tokens: int = 0) -> dict[str, float]:
    """Return the cost breakdown in USD for one request."""
    if model not in PRICING:
        raise KeyError(f"No pricing for model '{model}'. Add it to PRICING or use --pricing.")
    p = PRICING[model]
    uncached = max(input_tokens - cached_tokens, 0)
    input_cost = (uncached * p["input"] + cached_tokens * p["cached_input"]) / TOKENS_PER_UNIT
    output_cost = output_tokens * p["output"] / TOKENS_PER_UNIT
    return {"input_cost": input_cost, "output_cost": output_cost,
            "total_cost": input_cost + output_cost}


# ---------------------------------------------------------------------------
# 2. DATA STRUCTURES FOR TRACKING
# ---------------------------------------------------------------------------
@dataclass
class UsageRecord:
    """Token usage and cost of a single API request."""
    request_id: int
    timestamp: str
    model: str
    prompt_preview: str
    input_tokens: int
    output_tokens: int
    cached_tokens: int
    reasoning_tokens: int
    total_tokens: int
    input_cost: float
    output_cost: float
    total_cost: float
    latency_sec: float
    mock: bool = False


@dataclass
class UsageTracker:
    """Collects UsageRecords and produces summaries and reports."""
    budget_usd: float | None = None
    records: list[UsageRecord] = field(default_factory=list)
    _budget_warned: bool = False

    # -- recording --------------------------------------------------------
    def add(self, record: UsageRecord) -> None:
        self.records.append(record)
        self._check_budget()

    def _check_budget(self) -> None:
        if self.budget_usd is None:
            return
        spent = self.total_cost
        if spent >= self.budget_usd:
            print(f"\n  !! BUDGET EXCEEDED: ${spent:.6f} spent of ${self.budget_usd:.6f}")
        elif spent >= 0.8 * self.budget_usd and not self._budget_warned:
            self._budget_warned = True
            print(f"\n  !  Warning: 80% of budget used (${spent:.6f} of ${self.budget_usd:.6f})")

    def budget_exceeded(self) -> bool:
        return self.budget_usd is not None and self.total_cost >= self.budget_usd

    # -- totals -----------------------------------------------------------
    @property
    def total_input(self) -> int:
        return sum(r.input_tokens for r in self.records)

    @property
    def total_output(self) -> int:
        return sum(r.output_tokens for r in self.records)

    @property
    def total_tokens(self) -> int:
        return sum(r.total_tokens for r in self.records)

    @property
    def total_cost(self) -> float:
        return sum(r.total_cost for r in self.records)

    # -- analysis ---------------------------------------------------------
    def summary(self) -> dict:
        n = len(self.records)
        if n == 0:
            return {"requests": 0}
        by_model: dict[str, dict] = {}
        for r in self.records:
            m = by_model.setdefault(r.model, {"requests": 0, "input_tokens": 0,
                                              "output_tokens": 0, "total_cost": 0.0})
            m["requests"] += 1
            m["input_tokens"] += r.input_tokens
            m["output_tokens"] += r.output_tokens
            m["total_cost"] += r.total_cost
        priciest = max(self.records, key=lambda r: r.total_cost)
        input_cost = sum(r.input_cost for r in self.records)
        output_cost = sum(r.output_cost for r in self.records)
        return {
            "requests": n,
            "total_input_tokens": self.total_input,
            "total_output_tokens": self.total_output,
            "total_cached_tokens": sum(r.cached_tokens for r in self.records),
            "total_reasoning_tokens": sum(r.reasoning_tokens for r in self.records),
            "total_tokens": self.total_tokens,
            "total_input_cost_usd": round(input_cost, 8),
            "total_output_cost_usd": round(output_cost, 8),
            "total_cost_usd": round(self.total_cost, 8),
            "avg_tokens_per_request": round(self.total_tokens / n, 1),
            "avg_cost_per_request_usd": round(self.total_cost / n, 8),
            "output_to_input_ratio": round(self.total_output / max(self.total_input, 1), 2),
            "output_share_of_cost_pct": round(100 * output_cost / max(self.total_cost, 1e-12), 1),
            "avg_latency_sec": round(sum(r.latency_sec for r in self.records) / n, 2),
            "most_expensive_request": {"request_id": priciest.request_id,
                                       "prompt": priciest.prompt_preview,
                                       "cost_usd": round(priciest.total_cost, 8)},
            "by_model": by_model,
            "projection_1000_requests_usd": round(1000 * self.total_cost / n, 4),
            "budget_usd": self.budget_usd,
        }

    def what_if(self) -> dict[str, float]:
        """Cost of the same token usage on every priced model (for optimisation)."""
        result = {}
        for model in PRICING:
            cost = sum(calculate_cost(model, r.input_tokens, r.output_tokens,
                                      r.cached_tokens)["total_cost"] for r in self.records)
            result[model] = cost
        return dict(sorted(result.items(), key=lambda kv: kv[1]))

    def tips(self) -> list[str]:
        s = self.summary()
        if s["requests"] == 0:
            return []
        tips = []
        if s["output_share_of_cost_pct"] > 60:
            tips.append("Output tokens drive most of the cost: ask for shorter answers "
                        "or set --max-tokens.")
        if s["output_to_input_ratio"] < 0.3:
            tips.append("Prompts are long compared with answers: shorten the system prompt "
                        "or trim conversation history.")
        if len(self.records) >= 3 and self.records[-1].input_tokens > 3 * self.records[0].input_tokens:
            tips.append("Input tokens grow each turn because the whole history is resent: "
                        "summarise or limit history in long chats (--history-limit).")
        if s["total_reasoning_tokens"] > 0.5 * max(s["total_output_tokens"], 1):
            tips.append("Most output tokens are hidden reasoning tokens: try a lower "
                        "--reasoning-effort for simple tasks.")
        cheapest, cheapest_cost = next(iter(self.what_if().items()))
        current = self.total_cost
        if current > 0 and cheapest_cost < 0.7 * current:
            tips.append(f"The same usage on '{cheapest}' would cost ${cheapest_cost:.6f} "
                        f"({100 * (1 - cheapest_cost / current):.0f}% less) - consider it for simple tasks.")
        return tips or ["Usage looks efficient. No obvious savings found."]

    # -- reporting --------------------------------------------------------
    def print_report(self) -> None:
        s = self.summary()
        line = "=" * 78
        print(f"\n{line}\n{'TOKEN USAGE & COST REPORT':^78}\n{line}")
        if s["requests"] == 0:
            print("No requests were made.")
            return

        print(f"{'#':>3} {'Model':<13} {'Input':>8} {'Output':>8} {'Cached':>7} "
              f"{'Total':>8} {'Cost (USD)':>12} {'Time':>6}  Prompt")
        print("-" * 78)
        for r in self.records:
            prompt = (r.prompt_preview[:14] + "..") if len(r.prompt_preview) > 16 else r.prompt_preview
            print(f"{r.request_id:>3} {r.model:<13} {r.input_tokens:>8,} {r.output_tokens:>8,} "
                  f"{r.cached_tokens:>7,} {r.total_tokens:>8,} {r.total_cost:>12.6f} "
                  f"{r.latency_sec:>5.1f}s  {prompt}")
        print("-" * 78)

        print("\nSUMMARY")
        print(f"  Requests ............................ {s['requests']}")
        print(f"  Input tokens ........................ {s['total_input_tokens']:,}"
              f"  (cached: {s['total_cached_tokens']:,})")
        print(f"  Output tokens ....................... {s['total_output_tokens']:,}"
              f"  (reasoning: {s['total_reasoning_tokens']:,})")
        print(f"  Total tokens ........................ {s['total_tokens']:,}")
        print(f"  Input cost .......................... ${s['total_input_cost_usd']:.6f}")
        print(f"  Output cost ......................... ${s['total_output_cost_usd']:.6f}")
        print(f"  TOTAL ESTIMATED COST ................ ${s['total_cost_usd']:.6f}")
        print(f"  Average per request ................. {s['avg_tokens_per_request']:,} tokens, "
              f"${s['avg_cost_per_request_usd']:.6f}")
        print(f"  Output share of cost ................ {s['output_share_of_cost_pct']}%")
        print(f"  Average latency ..................... {s['avg_latency_sec']} s")
        print(f"  Projected cost for 1,000 requests ... ${s['projection_1000_requests_usd']:.4f}")
        mx = s["most_expensive_request"]
        print(f"  Most expensive request .............. #{mx['request_id']} "
              f"(${mx['cost_usd']:.6f}): {mx['prompt'][:30]}")
        if self.budget_usd is not None:
            used = 100 * self.total_cost / self.budget_usd if self.budget_usd else 0
            print(f"  Budget .............................. ${self.budget_usd:.4f} ({used:.1f}% used)")

        if len(s["by_model"]) > 1:
            print("\nBY MODEL")
            for model, m in s["by_model"].items():
                print(f"  {model:<14} {m['requests']:>3} req  {m['input_tokens']:>8,} in  "
                      f"{m['output_tokens']:>8,} out  ${m['total_cost']:.6f}")

        print("\nWHAT IF: same usage on other models")
        for model, cost in self.what_if().items():
            marker = "  <- used" if model in s["by_model"] else ""
            print(f"  {model:<14} ${cost:.6f}{marker}")

        print("\nOPTIMISATION TIPS")
        for tip in self.tips():
            print(f"  - {tip}")
        if any(r.mock for r in self.records):
            print("\n  NOTE: mock mode - tokens are estimates and no API calls were billed.")
        print(line)

    def export(self, report_dir: str) -> tuple[Path, Path]:
        """Save per-request CSV and a JSON report with summary and records."""
        out = Path(report_dir)
        out.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        csv_path = out / f"usage_{stamp}.csv"
        json_path = out / f"usage_report_{stamp}.json"

        with open(csv_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(asdict(self.records[0]).keys()))
            writer.writeheader()
            for r in self.records:
                writer.writerow(asdict(r))

        report = {
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            "pricing_usd_per_1m_tokens": PRICING,
            "summary": self.summary(),
            "what_if_costs_usd": {k: round(v, 8) for k, v in self.what_if().items()},
            "optimisation_tips": self.tips(),
            "requests": [asdict(r) for r in self.records],
        }
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2, ensure_ascii=False)
        return csv_path, json_path


# ---------------------------------------------------------------------------
# 3. TOKEN ESTIMATION (used before sending, and in --mock mode)
# ---------------------------------------------------------------------------
def estimate_tokens(text: str) -> int:
    """Estimate tokens with tiktoken if installed, else ~4 characters per token."""
    try:
        import tiktoken
        enc = tiktoken.get_encoding("o200k_base")
        return len(enc.encode(text))
    except Exception:
        return max(1, round(len(text) / 4))


def estimate_messages_tokens(messages: list[dict]) -> int:
    # ~3 tokens of overhead per message + 3 to prime the reply (OpenAI guidance)
    return sum(estimate_tokens(m["content"]) + 3 for m in messages) + 3


# ---------------------------------------------------------------------------
# 4. THE CHAT CLIENT
# ---------------------------------------------------------------------------
class ChatClient:
    """Sends prompts to the Chat Completions API and records usage."""

    def __init__(self, model: str, tracker: UsageTracker, system_prompt: str | None = None,
                 max_tokens: int | None = None, reasoning_effort: str | None = None,
                 mock: bool = False, history_limit: int | None = None):
        if model not in PRICING:
            raise SystemExit(f"Unknown model '{model}'. Priced models: {', '.join(PRICING)}. "
                             "Add yours with --pricing.")
        self.model = model
        self.tracker = tracker
        self.max_tokens = max_tokens
        self.reasoning_effort = reasoning_effort
        self.mock = mock
        self.history_limit = history_limit
        self.messages: list[dict] = []
        if system_prompt:
            self.messages.append({"role": "system", "content": system_prompt})

        self.client = None
        if not mock:
            try:
                from openai import OpenAI
            except ImportError:
                raise SystemExit("The 'openai' package is missing. Run: pip install openai")
            if not os.getenv("OPENAI_API_KEY"):
                raise SystemExit("OPENAI_API_KEY is not set. Create a .env file next to this "
                                 "script containing:\n    OPENAI_API_KEY=sk-...\n"
                                 "(copy .env.example), or run with --mock.")
            self.client = OpenAI()

    def _context(self) -> list[dict]:
        """System prompt + the last N conversation messages."""
        if not self.history_limit:
            return self.messages
        system = [m for m in self.messages if m["role"] == "system"]
        rest = [m for m in self.messages if m["role"] != "system"]
        return system + rest[-self.history_limit:]

    def ask(self, prompt: str, keep_history: bool = True) -> str:
        if not keep_history:
            self.messages = [m for m in self.messages if m["role"] == "system"]
        self.messages.append({"role": "user", "content": prompt})
        context = self._context()

        # Real-time pre-request estimate
        est_in = estimate_messages_tokens(context)
        est_cost = calculate_cost(self.model, est_in, 0)["input_cost"]
        print(f"  ~ estimated input: {est_in:,} tokens (~${est_cost:.6f}) -> sending...")

        start = time.perf_counter()
        if self.mock:
            reply, usage = self._mock_call(prompt, context)
        else:
            reply, usage = self._api_call(context)
        latency = time.perf_counter() - start

        self.messages.append({"role": "assistant", "content": reply})
        cost = calculate_cost(self.model, usage["input"], usage["output"], usage["cached"])
        record = UsageRecord(
            request_id=len(self.tracker.records) + 1,
            timestamp=datetime.now().isoformat(timespec="seconds"),
            model=self.model,
            prompt_preview=prompt.replace("\n", " ")[:80],
            input_tokens=usage["input"],
            output_tokens=usage["output"],
            cached_tokens=usage["cached"],
            reasoning_tokens=usage["reasoning"],
            total_tokens=usage["input"] + usage["output"],
            input_cost=round(cost["input_cost"], 10),
            output_cost=round(cost["output_cost"], 10),
            total_cost=round(cost["total_cost"], 10),
            latency_sec=round(latency, 3),
            mock=self.mock,
        )
        self.tracker.add(record)
        self._print_live(record)
        return reply

    def _api_call(self, context: list[dict]) -> tuple[str, dict]:
        params = {"model": self.model, "messages": context}
        if self.max_tokens:
            params["max_completion_tokens"] = self.max_tokens
        if self.reasoning_effort:
            params["reasoning_effort"] = self.reasoning_effort

        for attempt in range(3):
            try:
                response = self.client.chat.completions.create(**params)
                break
            except Exception as e:  # rate limit, network, etc.
                if attempt == 2:
                    raise
                wait = 2 ** attempt
                print(f"  API error ({type(e).__name__}: {e}). Retrying in {wait}s...")
                time.sleep(wait)

        u = response.usage
        prompt_details = getattr(u, "prompt_tokens_details", None)
        completion_details = getattr(u, "completion_tokens_details", None)
        usage = {
            "input": u.prompt_tokens,
            "output": u.completion_tokens,     # includes hidden reasoning tokens
            "cached": getattr(prompt_details, "cached_tokens", 0) or 0,
            "reasoning": getattr(completion_details, "reasoning_tokens", 0) or 0,
        }
        reply = response.choices[0].message.content or ""
        return reply, usage

    def _mock_call(self, prompt: str, context: list[dict]) -> tuple[str, dict]:
        time.sleep(0.2)
        reply = (f"[mock reply] This is a simulated answer to: '{prompt[:60]}'. "
                 "In real mode the model's response appears here. " * 2).strip()
        usage = {"input": estimate_messages_tokens(context),
                 "output": estimate_tokens(reply), "cached": 0, "reasoning": 0}
        return reply, usage

    def _print_live(self, r: UsageRecord) -> None:
        t = self.tracker
        print(f"  [#{r.request_id}] in {r.input_tokens:,} | out {r.output_tokens:,} | "
              f"total {r.total_tokens:,} tokens | cost ${r.total_cost:.6f} | {r.latency_sec:.2f}s")
        print(f"  [session] {len(t.records)} requests | {t.total_tokens:,} tokens | "
              f"${t.total_cost:.6f} so far")


# ---------------------------------------------------------------------------
# 5. COMMAND-LINE INTERFACE
# ---------------------------------------------------------------------------
def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Chat Completions client with token tracking "
                                             "and real-time cost estimation.")
    ap.add_argument("-m", "--model", default=DEFAULT_MODEL,
                    help=f"model name (default {DEFAULT_MODEL})")
    ap.add_argument("-p", "--prompt", action="append", default=[], help="prompt (repeatable)")
    ap.add_argument("-f", "--file", help="text file with one prompt per line")
    ap.add_argument("-i", "--interactive", action="store_true", help="interactive chat mode")
    ap.add_argument("-s", "--system", default="You are a helpful, concise assistant.",
                    help="system prompt")
    ap.add_argument("--max-tokens", type=int, help="limit output tokens per reply")
    ap.add_argument("--reasoning-effort", choices=["none", "minimal", "low", "medium", "high"],
                    help="reasoning effort for reasoning models")
    ap.add_argument("--history-limit", type=int,
                    help="send only the last N messages in multi-turn chats")
    ap.add_argument("--independent", action="store_true",
                    help="treat batch prompts as separate (no shared history)")
    ap.add_argument("--budget", type=float, help="session budget in USD (warns at 80%%, stops at 100%%)")
    ap.add_argument("--pricing", help="JSON file with extra/updated model prices")
    ap.add_argument("--report-dir", default="reports", help="folder for CSV/JSON reports")
    ap.add_argument("--no-export", action="store_true", help="do not save report files")
    ap.add_argument("--list-models", action="store_true", help="show the pricing table and exit")
    ap.add_argument("--mock", action="store_true", help="offline demo: no API calls, no cost")
    ap.add_argument("--env-file", help="path to a .env file (default: .env next to the script)")
    return ap.parse_args()


def show_pricing() -> None:
    print(f"\n{'Model':<14} {'Input':>9} {'Cached':>9} {'Output':>9}   (USD per 1M tokens)")
    for model, p in PRICING.items():
        print(f"{model:<14} {p['input']:>9.3f} {p['cached_input']:>9.3f} {p['output']:>9.3f}")


def main() -> None:
    args = parse_args()
    load_env_file(args.env_file)
    if args.pricing:
        load_custom_pricing(args.pricing)
    if args.list_models:
        show_pricing()
        return

    prompts = list(args.prompt)
    if args.file:
        prompts += [ln.strip() for ln in Path(args.file).read_text(encoding="utf-8").splitlines()
                    if ln.strip()]
    if not prompts and not args.interactive:
        args.interactive = True

    tracker = UsageTracker(budget_usd=args.budget)
    client = ChatClient(model=args.model, tracker=tracker, system_prompt=args.system,
                        max_tokens=args.max_tokens, reasoning_effort=args.reasoning_effort,
                        mock=args.mock, history_limit=args.history_limit)

    p = PRICING[args.model]
    print(f"Model: {args.model}  |  input ${p['input']}/1M  output ${p['output']}/1M"
          f"{'  |  MOCK MODE' if args.mock else ''}")

    try:
        for prompt in prompts:
            if tracker.budget_exceeded():
                print("Budget reached - skipping remaining prompts.")
                break
            print(f"\nYou: {prompt}")
            reply = client.ask(prompt, keep_history=not args.independent)
            print(f"\nAssistant: {reply}")

        if args.interactive:
            print("\nInteractive mode. Commands: 'stats' = running totals, 'exit' = finish.")
            while not tracker.budget_exceeded():
                try:
                    prompt = input("\nYou: ").strip()
                except EOFError:
                    break
                if not prompt:
                    continue
                if prompt.lower() in {"exit", "quit", "q"}:
                    break
                if prompt.lower() == "stats":
                    print(f"  {len(tracker.records)} requests | {tracker.total_tokens:,} tokens | "
                          f"${tracker.total_cost:.6f}")
                    continue
                reply = client.ask(prompt)
                print(f"\nAssistant: {reply}")
    except KeyboardInterrupt:
        print("\nInterrupted.")
    except Exception as e:
        print(f"\nError: {type(e).__name__}: {e}", file=sys.stderr)

    tracker.print_report()
    if tracker.records and not args.no_export:
        csv_path, json_path = tracker.export(args.report_dir)
        print(f"Reports saved:\n  {csv_path}\n  {json_path}")


if __name__ == "__main__":
    main()
