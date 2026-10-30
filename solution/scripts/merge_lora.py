"""Merge a LoRA adapter into its base model for vLLM (the Docker image ships plain weights), and count parameters.

    python scripts/merge_lora.py --base Qwen/Qwen3-14B --adapter ../runs/sft_s14c/adapter --out ../models/llm
    python scripts/merge_lora.py --count ../models/llm          # parameters of saved weights (no torch needed)

The merged model must stay within the competition cap (15B parameters); the count is printed and checked.
"""
import argparse
import glob
import json
import os
import struct
import sys

CAP = 15_000_000_000


def count_safetensors(model_dir):
    """Sum of tensor sizes from the safetensors headers (fast, no model load)."""
    total = 0
    for p in sorted(glob.glob(os.path.join(model_dir, "*.safetensors"))):
        with open(p, "rb") as f:
            n = struct.unpack("<Q", f.read(8))[0]
            header = json.loads(f.read(n))
        for k, v in header.items():
            if k != "__metadata__":
                size = 1
                for d in v["shape"]:
                    size *= d
                total += size
    return total


def merge(base, adapter, out, dtype="bfloat16"):
    import torch
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer

    model = AutoModelForCausalLM.from_pretrained(base, torch_dtype=getattr(torch, dtype), device_map="cpu")
    model = PeftModel.from_pretrained(model, adapter).merge_and_unload()
    model.save_pretrained(out, safe_serialization=True, max_shard_size="4GB")
    AutoTokenizer.from_pretrained(base).save_pretrained(out)
    n = sum(p.numel() for p in model.parameters())
    print(f"merged {base} + {adapter} -> {out}: {n:,} parameters", flush=True)
    return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base")
    ap.add_argument("--adapter")
    ap.add_argument("--out")
    ap.add_argument("--count", help="only count the parameters of this saved model")
    ap.add_argument("--dtype", default="bfloat16")
    args = ap.parse_args()
    if args.count:
        n = count_safetensors(args.count)
        print(f"{args.count}: {n:,} parameters ({n / 1e9:.2f}B)")
    elif args.base and args.adapter and args.out:
        n = merge(args.base, args.adapter, args.out, args.dtype)
        saved = count_safetensors(args.out)
        print(f"saved weights: {saved:,} parameters ({saved / 1e9:.2f}B)")
        n = max(n, saved)
    else:
        ap.error("--count DIR, or --base --adapter --out")
    if n > CAP:
        print(f"OVER THE CAP: {n:,} > {CAP:,}", file=sys.stderr)
        sys.exit(2)
    print(f"within the 15B cap")


if __name__ == "__main__":
    main()
