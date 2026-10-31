"""LoRA fine-tuning of the code-writing model on teacher examples (scripts/sft_data.py), then a merged copy for vLLM.

    python scripts/sft_train.py --data ../work/sft.jsonl --model Qwen/Qwen3-14B --out /content/student \
        [--exclude biz_104,biz_108] [--epochs 2]

Only the last assistant turn is trained on; the prompt is built with the same chat template and thinking switch
the agent uses at inference (enable_thinking=False), so training and serving see the same tokens.
--exclude keeps held-out shops out of training so they can still measure the student.
"""
import argparse
import json
import math
import os
import random

import torch
from peft import LoraConfig, get_peft_model
from transformers import AutoModelForCausalLM, AutoTokenizer, get_cosine_schedule_with_warmup


def encode(tok, messages, max_len):
    prompt = tok.apply_chat_template(messages[:-1], tokenize=False, add_generation_prompt=True,
                                     enable_thinking=False)
    target = messages[-1]["content"] + "<|im_end|>\n"
    p = tok(prompt, add_special_tokens=False)["input_ids"]
    t = tok(target, add_special_tokens=False)["input_ids"]
    if len(p) + len(t) > max_len:
        return None
    return p + t, [-100] * len(p) + t


def tail_loss(model, x, y):
    """Cross-entropy on the trained span only. The prompt is ~90% of each example; full-vocab logits for it (fp32, 16k x 152k
    = 9.7 GB) are what runs a 40 GB card out of memory, so the logits are computed just for the positions whose next
    token is a target (label != -100). Same value as the model's own loss over those positions."""
    base = model.get_base_model() if hasattr(model, "get_base_model") else model
    h = base.model(input_ids=x).last_hidden_state
    shift_y = y[:, 1:]
    keep = shift_y != -100
    logits = base.lm_head(h[:, :-1][keep]).float()
    return torch.nn.functional.cross_entropy(logits, shift_y[keep])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--exclude", default="", help="comma-separated business ids kept out of training")
    ap.add_argument("--epochs", type=float, default=2)
    ap.add_argument("--lr", type=float, default=1e-4)
    ap.add_argument("--rank", type=int, default=32)
    ap.add_argument("--accum", type=int, default=16)
    ap.add_argument("--max-len", type=int, default=28000)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--adapter-out", help="also keep the LoRA adapter here (small: what the Docker image ships)")
    ap.add_argument("--quant", choices=["none", "4bit"], default="none",
                    help="4bit: QLoRA (nf4 base, needs bitsandbytes) for GPUs under 80 GB; the adapter still merges "
                         "into the bf16 base with scripts/merge_lora.py")
    ap.add_argument("--loss", choices=["tail", "full"], default="tail",
                    help="tail: logits only for the trained tokens (fits a 40 GB card); full: the model's own loss")
    args = ap.parse_args()
    random.seed(args.seed)
    torch.manual_seed(args.seed)

    exclude = set(filter(None, args.exclude.split(",")))
    tok = AutoTokenizer.from_pretrained(args.model)
    rows = []
    with open(args.data, encoding="utf-8") as f:
        for line in f:
            ex = json.loads(line)
            if ex["business_id"] in exclude:
                continue
            enc = encode(tok, ex["messages"], args.max_len)
            if enc:
                rows.append(enc)
    print(f"{len(rows)} training examples (excluded shops: {sorted(exclude)})", flush=True)

    quant = None
    if args.quant == "4bit":
        # QLoRA: the 14B base in nf4 takes ~9 GB instead of 29.5 GB, so 16k-token examples fit a 40 GB card
        from transformers import BitsAndBytesConfig
        quant = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_use_double_quant=True,
                                   bnb_4bit_compute_dtype=torch.bfloat16)
    model = AutoModelForCausalLM.from_pretrained(args.model, dtype=torch.bfloat16, device_map="cuda",
                                                 attn_implementation="sdpa", quantization_config=quant)
    if quant is not None:
        from peft import prepare_model_for_kbit_training
        model = prepare_model_for_kbit_training(model, use_gradient_checkpointing=True,
                                                gradient_checkpointing_kwargs={"use_reentrant": False})
    else:
        model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
        model.enable_input_require_grads()
    model = get_peft_model(model, LoraConfig(r=args.rank, lora_alpha=2 * args.rank, lora_dropout=0.0,
                                             target_modules=["q_proj", "k_proj", "v_proj", "o_proj",
                                                             "gate_proj", "up_proj", "down_proj"],
                                             task_type="CAUSAL_LM"))
    model.print_trainable_parameters()
    opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=args.lr, weight_decay=0.0)
    steps = math.ceil(len(rows) * args.epochs / args.accum)
    sched = get_cosine_schedule_with_warmup(opt, max(1, steps // 20), steps)
    model.train()
    order, step, seen, run_loss = [], 0, 0, 0.0
    while step < steps:
        if not order:
            order = list(range(len(rows)))
            random.shuffle(order)
        ids, labels = rows[order.pop()]
        x = torch.tensor([ids], device="cuda")
        y = torch.tensor([labels], device="cuda")
        # bf16 autocast keeps q/k/v in bf16 so sdpa uses the flash kernel: the 4-bit path upcasts the norms to fp32 and the
        # fp32 math kernel materialises the 16k x 16k attention matrix (36 GB)
        with torch.autocast(device_type=x.device.type, dtype=torch.bfloat16, enabled=x.is_cuda):
            loss = (tail_loss(model, x, y) if args.loss == "tail" else model(input_ids=x, labels=y).loss) / args.accum
        loss.backward()
        run_loss += loss.item()
        seen += 1
        if seen % args.accum == 0:
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
            sched.step()
            opt.zero_grad(set_to_none=True)
            step += 1
            if step % 10 == 0 or step == steps:
                print(f"step {step}/{steps} loss {run_loss / 10:.4f}", flush=True)
                run_loss = 0.0
    if args.adapter_out:
        model.save_pretrained(args.adapter_out)
        print(f"adapter -> {args.adapter_out}", flush=True)
    if quant is not None:
        # merging into a 4-bit base would quantise the result: the caller merges the adapter into the bf16 base
        print("4-bit base: merge with scripts/merge_lora.py --base <bf16 model> --adapter <adapter-out>", flush=True)
        return
    model = model.merge_and_unload()
    model.save_pretrained(args.out, safe_serialization=True)
    tok.save_pretrained(args.out)
    print(f"merged model -> {args.out}", flush=True)


if __name__ == "__main__":
    main()
