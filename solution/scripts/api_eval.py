"""Run the pipeline through a paid OpenAI-compatible endpoint (OpenRouter by default) with a cost cap (M2).

    DATAMATE_API_KEY=... DATAMATE_API_MODEL=qwen/qwen3.8-27b \
    python scripts/api_eval.py --split ../train/train --out ../runs/api_q38_hard --ids ../work/hardset_v1_ids.json \
        --max-usd 2 [--samples 1 --min-votes 1 --workers 8 ...predict.py arguments]

Rules (work/PROMPT_CLAUDE_CODE.md §2b): the key comes only from DATAMATE_API_KEY (never printed, logged or
written); the endpoint from DATAMATE_API_URL (default https://openrouter.ai/api/v1); the model from
DATAMATE_API_MODEL or --model. Thinking is turned off (reasoning.enabled false; --reasoning low for endpoints that refuse that), max_tokens <= 1500, provider
sorted by price, at most 8 concurrent requests, 429 / 5xx retried with 1-2-4-8 s back-off (4 tries). Before the
run GET /key reports usage and limit (OpenRouter). Every call appends token counts and the cost the endpoint
reports (usage.cost) to <out>/cost.jsonl; the run stops answering once --max-usd is reached (the remaining
questions abstain). One sample per question by default (C1 tier). The outputs of Claude / GPT / Gemini models are
for diagnosis only: never written into training data.
"""
import argparse
import json
import os
import sys
import threading
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datamate import agent  # noqa: E402

DEFAULT_URL = "https://openrouter.ai/api/v1"


def key_status(url, key):
    """OpenRouter key usage / limit (no key printed), or None for other endpoints."""
    if "openrouter" not in url:
        return None
    req = urllib.request.Request(url.rstrip("/") + "/key", headers={"Authorization": "Bearer " + key})
    try:
        d = json.load(urllib.request.urlopen(req, timeout=20))["data"]
    except Exception as e:  # noqa: BLE001
        return {"error": f"{type(e).__name__}: {str(e)[:100]}"}
    return {k: d.get(k) for k in ("limit", "limit_remaining", "usage", "usage_daily", "is_free_tier")}


class Budget:
    def __init__(self, max_usd, path):
        self.max_usd, self.path, self.spent, self.calls = max_usd, path, 0.0, 0
        self.lock = threading.Lock()
        self.stopped = False

    def add(self, model, usage, elapsed):
        cost = float((usage or {}).get("cost") or 0.0)
        with self.lock:
            self.spent += cost
            self.calls += 1
            rec = {"t": round(time.time(), 1), "model": model, "prompt_tokens": (usage or {}).get("prompt_tokens"),
                   "completion_tokens": (usage or {}).get("completion_tokens"),
                   "cached_tokens": ((usage or {}).get("prompt_tokens_details") or {}).get("cached_tokens"),
                   "cost": cost, "spent": round(self.spent, 6), "elapsed_s": round(elapsed, 2)}
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec) + "\n")
            if self.spent >= self.max_usd and not self.stopped:
                self.stopped = True
                print(f"[api] cost cap reached: ${self.spent:.4f} >= ${self.max_usd} after {self.calls} calls; "
                      f"the remaining questions abstain", flush=True)


class ApiLLM(agent.LLM):
    """agent.LLM for a paid endpoint: no vLLM-only parameters, thinking off, usage accounting, retries."""

    def __init__(self, url, key, model, budget, timeout=180, max_tokens=1500, reasoning="off"):
        super().__init__(base_url=url, model=model, timeout=timeout)
        from openai import OpenAI
        self.client = OpenAI(base_url=url, api_key=key, timeout=timeout, max_retries=0)
        self.reasoning = reasoning  # "off", or an OpenRouter effort level for endpoints that cannot disable it
        self.budget, self.max_tokens = budget, (min(max_tokens, 1500) if reasoning == "off" else max_tokens)
        self.openrouter = "openrouter" in url
        self.sem = threading.Semaphore(8)

    def describe(self):  # manifest: the endpoint and model id, never the key; no /models listing (huge on OpenRouter)
        return {"endpoint": str(self.client.base_url), "model": self.model, "api": True, "reasoning": self.reasoning,
                "max_tokens": self.max_tokens}

    def chat(self, messages, max_tokens=None, temperature=0.0, seed=0):
        return self.chat_meta(messages, max_tokens, temperature, seed)[0]

    def chat_meta(self, messages, max_tokens=None, temperature=0.0, seed=0):
        if self.budget.stopped:
            raise RuntimeError("cost cap reached")
        extra = {}
        if self.openrouter:
            reasoning = {"enabled": False} if self.reasoning == "off" else {"effort": self.reasoning}
            extra = {"reasoning": reasoning, "provider": {"sort": "price"}, "usage": {"include": True}}
        delay = 1
        for attempt in range(4):
            t0 = time.time()
            try:
                with self.sem:
                    r = self.client.chat.completions.create(
                        model=self.model, messages=messages, temperature=temperature, seed=seed,
                        max_tokens=min(max_tokens or self.max_tokens, self.max_tokens), extra_body=extra or None)
                usage = r.usage.model_dump() if getattr(r, "usage", None) else {}
                self.budget.add(self.model, usage, time.time() - t0)
                return (r.choices[0].message.content or "",
                        agent.response_meta(r, min(max_tokens or self.max_tokens, self.max_tokens)))
            except Exception as e:  # noqa: BLE001
                status = getattr(e, "status_code", None)
                retry = status in (429, 500, 502, 503, 504) or status is None
                if attempt == 3 or not retry:
                    raise
                print(f"[api] {type(e).__name__} {status}: retry in {delay}s", flush=True)
                time.sleep(delay)
                delay *= 2


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--model", default=os.environ.get("DATAMATE_API_MODEL", ""))
    ap.add_argument("--max-usd", type=float, default=2.0)
    ap.add_argument("--max-tokens", type=int, default=1500)
    ap.add_argument("--reasoning", default="off", choices=("off", "low", "medium", "high"),
                    help="OpenRouter reasoning effort for endpoints where it cannot be disabled (reasoning tokens are "
                         "billed; raise --max-tokens with it)")
    ap.add_argument("--min-balance", type=float, default=0.0,
                    help="stop before starting when limit_remaining is below this (OpenRouter)")
    ap.add_argument("rest", nargs="*", help="predict.py arguments (default: --samples 1 --min-votes 1 --workers 8)")
    args = ap.parse_args()
    url = os.environ.get("DATAMATE_API_URL", DEFAULT_URL)
    key = os.environ.get("DATAMATE_API_KEY", "")
    if not key:
        sys.exit("DATAMATE_API_KEY is not set")
    if not args.model:
        sys.exit("--model or DATAMATE_API_MODEL is required")
    st = key_status(url, key)
    print(f"[api] endpoint {url} model {args.model} key status {st}", flush=True)
    if st and st.get("limit_remaining") is not None and st["limit_remaining"] < args.min_balance:
        sys.exit(f"[api] limit_remaining {st['limit_remaining']} < {args.min_balance}: not starting")
    os.makedirs(args.out, exist_ok=True)
    budget = Budget(args.max_usd, os.path.join(args.out, "cost.jsonl"))
    with open(os.path.join(args.out, "api_run.json"), "w", encoding="utf-8") as f:
        json.dump({"endpoint": url, "model": args.model, "max_usd": args.max_usd, "key_status": st,
                   "args": args.rest, "started": time.strftime("%Y-%m-%d %H:%M:%S")}, f, indent=1)
    agent.LLM = lambda *a, **k: ApiLLM(url, key, args.model, budget, max_tokens=args.max_tokens, reasoning=args.reasoning)  # predict uses it
    import predict
    rest = args.rest or ["--samples", "1", "--min-votes", "1", "--workers", "8"]
    if "--full-log" not in rest:  # the full prompts and replies of a paid run are its only record
        rest = rest + ["--full-log"]
    sys.argv = ["predict.py", "--split", args.split, "--out", args.out] + rest
    try:
        predict.main()
    finally:
        print(f"[api] {budget.calls} calls, ${budget.spent:.4f} spent (cap ${args.max_usd}); key status now "
              f"{key_status(url, key)}", flush=True)


if __name__ == "__main__":
    main()
