"""P4: continue-train the student from an existing LoRA adapter (s14o) on a mix of old teacher examples and new
synthetic examples. Never from the base (lesson s14r).

    python tools/xuong/sft_continue.py --base Qwen/Qwen3-14B --adapter models/adapters/s14o/adapter \
        --old work/xuong/sft_old.jsonl --new work/xuong/sft_syn.jsonl --dev work/xuong/sft_dev_old.jsonl work/xuong/sft_dev_comp.jsonl \
        --exclude biz_104,... --steps 150 --lr 3e-5 --out /tmp/s14x/adapter --merged /tmp/student --manifest /tmp/s14x/manifest.json

Checks before any optimizer step (each failure stops the run with a non-zero exit):
  * adapter_config.base_model_name_or_path == --base; r / alpha / target modules printed and recorded;
  * step-0 loss on --check-n fixed old examples with the adapter vs with the adapter disabled: the adapter must be
    at least --min-gain times lower (the s14o eval loss was never recorded; this is the "nạp đúng" test), and when
    --ref-loss is given the adapter loss must be within 20 % of it.
Then --preflight (1 step: VRAM + time) or the real run: a NEW AdamW, cosine schedule with warmup, grad clip 1.0,
tail loss exactly as sft_train.py, mixed sampling old/new by --old-share, dev loss every --eval-every steps; the run
stops on NaN/inf and when the old-data dev loss drifts more than --max-old-drift above its step-0 value.
Manifest: sha256 + counts of every data file, max_len (tokens/example), optimizer steps, effective batch, tokens/step,
lr, schedule, warmup, clip, seed, requested and realised mix, all losses, VRAM peak, wall time.
"""
import argparse
import hashlib
import json
import math
import os
import random
import sys
import time

import torch
from peft import PeftModel
from transformers import AutoModelForCausalLM, AutoTokenizer, get_cosine_schedule_with_warmup

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "solution", "scripts"))
from sft_train import encode, tail_loss  # noqa: E402  (same tokenisation and loss as the s14o training)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_rows(path, tok, max_len, exclude, limit=None, seed=0):
    rows, skipped_len, skipped_ex = [], 0, 0
    with open(path, encoding="utf-8") as f:
        for line in f:
            ex = json.loads(line)
            if ex.get("business_id") in exclude:
                skipped_ex += 1
                continue
            enc = encode(tok, ex["messages"], max_len)
            if enc is None:
                skipped_len += 1
                continue
            rows.append(enc)
    if limit and len(rows) > limit:
        rows = random.Random(seed).sample(rows, limit)
    return rows, {"path": path, "sha256": sha256(path), "n_used": len(rows), "skipped_excluded": skipped_ex,
                  "skipped_too_long": skipped_len, "tokens_mean": round(sum(len(r[0]) for r in rows) / max(1, len(rows)))}


@torch.no_grad()
def mean_loss(model, rows):
    model.eval()
    tot = 0.0
    for ids, labels in rows:
        x = torch.tensor([ids], device="cuda")
        y = torch.tensor([labels], device="cuda")
        with torch.autocast(device_type="cuda", dtype=torch.bfloat16):
            tot += tail_loss(model, x, y).item()
    model.train()
    return tot / max(1, len(rows))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--adapter", required=True)
    ap.add_argument("--old", required=True, help="teacher examples (same recipe as s14o)")
    ap.add_argument("--new", required=True, help="synthetic examples (tools/xuong/sft_export.py)")
    ap.add_argument("--dev", nargs="*", default=[], help="dev files; the FIRST one must be old-data dev (drift gate)")
    ap.add_argument("--dev-n", type=int, default=60, help="examples per dev file")
    ap.add_argument("--exclude", default="", help="comma-separated business ids kept out of old data (held-out shops)")
    ap.add_argument("--old-share", type=float, default=0.5)
    ap.add_argument("--steps", type=int, default=150, help="optimizer steps")
    ap.add_argument("--lr", type=float, default=3e-5)
    ap.add_argument("--warmup", type=float, default=0.1, help="fraction of steps")
    ap.add_argument("--accum", type=int, default=16)
    ap.add_argument("--max-len", type=int, default=28000)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--check-n", type=int, default=200)
    ap.add_argument("--min-gain", type=float, default=2.0, help="base loss / adapter loss must be at least this")
    ap.add_argument("--ref-loss", type=float, default=None, help="reference eval loss of the adapter, if known")
    ap.add_argument("--eval-every", type=int, default=25)
    ap.add_argument("--max-old-drift", type=float, default=0.25, help="stop when old dev loss > (1+x) * step-0 value")
    ap.add_argument("--preflight", action="store_true", help="1 optimizer step then exit")
    ap.add_argument("--out", required=True, help="adapter output dir")
    ap.add_argument("--merged", default=None, help="also merge into the bf16 base and save here")
    ap.add_argument("--manifest", required=True)
    args = ap.parse_args()
    if args.lr > 5e-5:
        sys.exit(f"lr {args.lr} > 5e-5 (P4 rule)")
    random.seed(args.seed)
    torch.manual_seed(args.seed)
    t_start = time.time()
    manifest = {"args": vars(args), "max_len_tokens_per_example": args.max_len, "clip_grad_norm": 1.0,
                "schedule": "cosine_with_warmup", "optimizer": "AdamW(new, weight_decay=0)", "events": []}

    cfg = json.load(open(os.path.join(args.adapter, "adapter_config.json"), encoding="utf-8"))
    manifest["adapter"] = {"path": args.adapter, "base_model_name_or_path": cfg["base_model_name_or_path"], "r": cfg["r"],
                           "lora_alpha": cfg["lora_alpha"], "target_modules": sorted(cfg["target_modules"]),
                           "sha256_weights": sha256(os.path.join(args.adapter, "adapter_model.safetensors"))}
    if cfg["base_model_name_or_path"] != args.base:
        sys.exit(f"adapter base {cfg['base_model_name_or_path']} != --base {args.base}")
    print("adapter:", manifest["adapter"], flush=True)

    tok = AutoTokenizer.from_pretrained(args.base)
    exclude = set(filter(None, args.exclude.split(",")))
    old, old_info = load_rows(args.old, tok, args.max_len, exclude)
    new, new_info = load_rows(args.new, tok, args.max_len, set())
    devs = []
    for d in args.dev:
        rows, info = load_rows(d, tok, args.max_len, set(), limit=args.dev_n, seed=args.seed)  # dev may be held-out shops
        devs.append((os.path.basename(d), rows))
        manifest.setdefault("dev", []).append(info)
    manifest["old"], manifest["new"] = old_info, new_info
    print("old:", old_info, "\nnew:", new_info, flush=True)
    if not old or not new:
        sys.exit("empty data")
    check_rows = random.Random(1234).sample(old, min(args.check_n, len(old)))

    model = AutoModelForCausalLM.from_pretrained(args.base, dtype=torch.bfloat16, device_map="cuda", attn_implementation="sdpa")
    model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    model.enable_input_require_grads()
    model = PeftModel.from_pretrained(model, args.adapter, is_trainable=True)
    model.print_trainable_parameters()

    # --- step-0 check: the adapter must be loaded and effective
    loss_adapter = mean_loss(model, check_rows)
    with model.disable_adapter():
        loss_base = mean_loss(model, check_rows)
    gain = loss_base / max(loss_adapter, 1e-9)
    manifest["step0_check"] = {"n": len(check_rows), "loss_adapter": loss_adapter, "loss_base_disabled": loss_base, "gain": gain}
    print(f"step-0 check on {len(check_rows)} old examples: adapter {loss_adapter:.4f} vs base {loss_base:.4f} (x{gain:.1f})", flush=True)
    if gain < args.min_gain:
        manifest["stopped"] = "adapter not effective at step 0"
        json.dump(manifest, open(args.manifest, "w"), indent=1)
        sys.exit(manifest["stopped"])
    if args.ref_loss is not None and abs(loss_adapter - args.ref_loss) / args.ref_loss > 0.2:
        manifest["stopped"] = f"step-0 loss {loss_adapter:.4f} deviates > 20% from reference {args.ref_loss}"
        json.dump(manifest, open(args.manifest, "w"), indent=1)
        sys.exit(manifest["stopped"])
    dev0 = {name: mean_loss(model, rows) for name, rows in devs}
    manifest["dev_losses"] = [{"step": 0, **dev0}]
    print("dev step 0:", {k: round(v, 4) for k, v in dev0.items()}, flush=True)

    # --- new optimizer, cosine with warmup
    steps = 1 if args.preflight else args.steps
    opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=args.lr, weight_decay=0.0)
    warm = max(1, int(round(args.warmup * args.steps)))
    sched = get_cosine_schedule_with_warmup(opt, warm, args.steps)
    manifest.update({"optimizer_steps": steps, "effective_batch": args.accum, "warmup_steps": warm, "lr": args.lr})

    rng = random.Random(args.seed)
    pools = {"old": [], "new": []}
    rows_by = {"old": old, "new": new}

    def draw():
        kind = "old" if rng.random() < args.old_share else "new"
        if not pools[kind]:
            pools[kind] = list(range(len(rows_by[kind])))
            rng.shuffle(pools[kind])
        return kind, rows_by[kind][pools[kind].pop()]

    model.train()
    torch.cuda.reset_peak_memory_stats()
    step, seen, run_loss, mix, toks = 0, 0, 0.0, {"old": 0, "new": 0}, 0
    t0 = time.time()
    while step < steps:
        kind, (ids, labels) = draw()
        mix[kind] += 1
        toks += len(ids)
        x = torch.tensor([ids], device="cuda")
        y = torch.tensor([labels], device="cuda")
        with torch.autocast(device_type="cuda", dtype=torch.bfloat16):
            loss = tail_loss(model, x, y) / args.accum
        if not torch.isfinite(loss):
            manifest["stopped"] = f"non-finite loss at step {step}"
            json.dump(manifest, open(args.manifest, "w"), indent=1)
            sys.exit(manifest["stopped"])
        loss.backward()
        run_loss += loss.item()
        seen += 1
        if seen % args.accum == 0:
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
            sched.step()
            opt.zero_grad(set_to_none=True)
            step += 1
            if step % 5 == 0 or step == steps or step == 1:
                print(f"step {step}/{steps} loss {run_loss / min(5, step):.4f} lr {sched.get_last_lr()[0]:.2e} "
                      f"mix {mix} {(time.time() - t0) / step:.0f}s/step", flush=True)
                run_loss = 0.0
            if devs and (step % args.eval_every == 0 or step == steps):
                dl = {name: mean_loss(model, rows) for name, rows in devs}
                manifest["dev_losses"].append({"step": step, **dl})
                print(f"dev step {step}:", {k: round(v, 4) for k, v in dl.items()}, flush=True)
                first = devs[0][0]
                if dl[first] > (1 + args.max_old_drift) * dev0[first]:
                    manifest["stopped"] = f"old dev loss drift {dl[first]:.4f} vs step-0 {dev0[first]:.4f} at step {step}"
                    print(manifest["stopped"], flush=True)
                    break
    manifest.update({"realised_mix": mix, "realised_old_share": mix["old"] / max(1, sum(mix.values())),
                     "tokens_per_step": toks / max(1, step), "steps_done": step,
                     "vram_peak_gb": torch.cuda.max_memory_allocated() / 1e9, "train_seconds": time.time() - t0,
                     "seconds_per_step": (time.time() - t0) / max(1, step)})
    print({k: manifest[k] for k in ("realised_mix", "tokens_per_step", "vram_peak_gb", "seconds_per_step")}, flush=True)
    if args.preflight:
        manifest["preflight"] = True
        json.dump(manifest, open(args.manifest, "w"), indent=1)
        print("preflight ok", flush=True)
        return
    os.makedirs(args.out, exist_ok=True)
    model.save_pretrained(args.out)
    manifest["out_adapter_sha256"] = sha256(os.path.join(args.out, "adapter_model.safetensors"))
    print(f"adapter -> {args.out}", flush=True)
    if args.merged and "stopped" not in manifest:
        model = model.merge_and_unload()
        model.save_pretrained(args.merged, safe_serialization=True, max_shard_size="5GB")
        tok.save_pretrained(args.merged)
        print(f"merged model -> {args.merged}", flush=True)
    manifest["wall_seconds"] = time.time() - t_start
    json.dump(manifest, open(args.manifest, "w"), indent=1)


if __name__ == "__main__":
    main()
