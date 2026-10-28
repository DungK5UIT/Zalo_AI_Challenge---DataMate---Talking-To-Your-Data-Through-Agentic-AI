# DataMate: teacher distillation, SFT, TIR and tools. Research report (2026-10-28)

Scope: evaluate the proposed plan B1–B5 against this competition and the current pipeline, and say what to try first.
Nothing here was trained or submitted. No source code, run, submission or log was modified to write it.

Labels used for every claim:
- **[measured]** — computed in this repo on train references (paired, seed 31, 150 questions, 5 per shop)
- **[paper]** — reported by a paper's own authors (link given)
- **[hypothesis]** — my expectation, unproven, with the experiment that would test it

---

## 1. Competition and baseline diagnosis

**What the task really is.** It is not a coding competition. It is Vietnamese question answering over a small
shop's messy files (CSV / Excel / SQLite). The scoring is Penalized Accuracy: +1 correct, 0 abstain, −1 wrong,
and "unanswerable" counts as a correct answer only when the data truly cannot answer.
Writing code is only the means. The things that actually move the score are:
1. reading chat Vietnamese correctly;
2. applying the rulebook's conventions (valid orders, periods, ties);
3. knowing when to abstain.

**Constraints that shape every option (rules.md):**

| Constraint | Consequence for B1–B5 |
|---|---|
| ≤ 15B parameters across all models at inference, counting every MoE expert | Qwen3-Coder is out: it ships only as 30B-A3B, 480B-A35B and Coder-Next (≈80B-A3B, third-party figure). Qwen3-14B (14.8B dense) is at the cap, so there is no room for a second model. |
| Weights released before 1/10/2026; fine-tuning allowed | A LoRA of Qwen3-14B, merged into the weights, is allowed. |
| Fully offline; 2×RTX 5090 (32 GB each); 6 h including loading | 14B bf16 needs tensor parallelism 2 (already `--tensor-parallel-size $TP`). Any agent loop must fit in 6 h. |
| Deterministic: \|PA uploaded − PA re-run\| ≤ 0.03 | Sampling has fixed seeds. Multi-turn loops multiply the places where nondeterminism can creep in. |
| Training data: train set, self-synthesized, public datasets; never test data | Training on train references is fine. Public/private questions can be used for inference only. |
| Private test has business types absent from train and public | Anything fitted to the 30 train shops can overfit. Evaluation must hold out whole shops. |
| Ties broken by inference time | Cheaper inference is worth a little. |
| Docker image due Nov 16 (19 days from now) | A broken image scores nothing. Building and testing it outranks every experiment below. |

**Current pipeline (v7):** Qwen3-14B (no-think, vLLM, bf16) writes pandas code over normalised tables plus
helpers, guided by deterministic hints (time phrases → helper calls, topic recipes, money amounts, entity names).
A subprocess executor runs the code, with one repair on error. Six samples are majority-voted (min 3 votes),
followed by gates (zero, empty list, walk-in customer, share outside 0–100, one value for several) and
deterministic unanswerable checks before the LLM. Exact early stop cuts about 41% of samples with identical answers.

**Where the errors are [measured].** For each question I checked whether *any* sample was right:

| Decision rule (150 train questions) | correct | wrong, but some sample right (selection error) | wrong, no sample right (generation error) | abstain, some sample right | abstain, no sample right | PA |
|---|---|---|---|---|---|---|
| e18, 6 samples, ≥3 votes | 134 | 6 | 3 | 2 | 5 | +0.833 |
| e17_rx + e18 pooled, 12 samples, ≥6 votes | 137 | 5 | 2 | 2 | 4 | +0.867 |

Read this as follows:
- On train, the student already produces a correct program for **about 96%** of questions (144/150 with 12 samples).
- What remains is mostly **selection and calibration**: 7 of 13 non-correct questions had a right sample that
  the vote did not pick or did not trust.
- Perfect selection over the 12 samples would give at most +0.947. Better *generation* (what SFT or RL buy)
  can rescue at most 6 questions (+0.04 before counting new mistakes).

**But train is not the test.**
- On the public test, v7 abstains on 132/1000 questions (13%), against 6/150 (4%) on train.
- My estimate for public is +0.47 to +0.52, against +0.87 on train. v5's real public score was +0.419.
- So public differs from train: other shops, more chat Vietnamese, other business types. Private will add
  business types again.
- The deterministic fixes measured so far gave **+0.107 ± 0.048** (e16_rx → e18, 23 better / 7 worse) [measured].
  That is the largest effect seen in this project. They came from reading audit failures, not from training.

**Diagnosis.** The binding constraints are robustness to unseen shops and phrasing, plus calibration. Raw coding
ability is not one of them. Any plan has to be judged on held-out *shops*, not on held-out questions.

## 2. Relevant coding-agent architectures and tools

| Architecture | Idea | Fit here |
|---|---|---|
| Single-shot program (PAL/PoT style) | One program per question, execute, answer | This is our sample unit already. |
| Self-consistency over executions / MBR-exec | Sample many programs, vote on their *executed outputs* | This is our voting. MBR-exec ([paper] arXiv 2204.11454) is the formal version. |
| Self-Debug / execution feedback | Feed the error or output back and repair | We do one repair on error. Repair on suspicious output (not just on exceptions) is unexplored. |
| CodeAct | Actions are executable Python; observations come back; multi-turn | The natural form of a "look at the data, then answer" loop. |
| ToRA (tool-integrated reasoning) | Interleave rationale and code; trained on teacher trajectories | Format and training recipe for B3. |
| SWE-agent / OpenHands | Agent–computer interface: a small set of well-designed commands, event stream of action/observation | Lesson: tool *design* (few, clear, bounded outputs) matters more than the number of tools. |
| Agentless | Fixed pipeline (localize → repair → validate) beats open agents on cost | Lesson: a fixed pipeline with targeted steps is often better than free agency. This matches our results. |
| GenSelect (AIMO-2 winner) | The model reads N candidate solutions and picks one | A selection method aimed exactly at our measured error type. |

## 3. Literature review (claims are the authors' own unless marked)

- **ToRA** — Gou et al. 2023, [arXiv 2309.17452](https://arxiv.org/abs/2309.17452). Trains models on interleaved
  rationale + program + execution-output trajectories collected from a strong teacher, plus "output space shaping"
  (adding the student's own valid trajectories). It reports large gains on math benchmarks at 7B–70B. *Relevance:*
  the template for B3, but the domain is math, where answers are cheap to verify. Ours are verifiable too, via
  train references.
- **CodeAct** — Wang et al. 2024, [arXiv 2402.01030](https://arxiv.org/abs/2402.01030). Code as the action space.
  It reports up to 20 points higher success than JSON/text actions and releases CodeActInstruct (7k multi-turn
  trajectories). *Relevance:* supports keeping actions as pandas code rather than inventing JSON tools.
- **SWE-agent** — Yang et al. 2024, [arXiv 2405.15793](https://arxiv.org/abs/2405.15793). The interface design (concise
  commands, truncated outputs, guard rails) drives performance.
- **Agentless** — Xia et al. 2024, [arXiv 2407.01489](https://arxiv.org/abs/2407.01489). A simple three-phase
  pipeline reports 32% on SWE-bench Lite at low cost, competitive with agents at the time.
- **OpenHands** — Wang et al. 2024, [arXiv 2407.16741](https://arxiv.org/abs/2407.16741). Event-stream agent platform.
- **Self-Debug** — Chen et al. 2023, [arXiv 2304.05128](https://arxiv.org/abs/2304.05128). Reports +2–3% on Spider
  text-to-SQL without unit tests and up to +12% where tests exist. *Relevance:* we have no tests at inference,
  so expect the small end.
- **MBR-exec** — Shi et al. 2022, [arXiv 2204.11454](https://arxiv.org/abs/2204.11454). Selecting by agreement of
  execution results beats likelihood-based selection.
- **Query and Conquer** — [arXiv 2503.24364](https://arxiv.org/abs/2503.24364). Execution-guided selection for
  text-to-SQL.
- **AIMO-2 winning solution (NVIDIA)** — [arXiv 2504.16891](https://arxiv.org/abs/2504.16891). 1.7M TIR solutions
  were generated by large teachers and filtered by answer. The authors report that GenSelect (the model picks
  among candidates) beats majority voting, and they deployed a 14B model under competition limits. *Relevance:* the
  closest analogue (14B, offline, time limit, verifiable answers). But their data scale (millions) is far beyond
  what we can make in 19 days.
- **Arctic-Text2SQL-R1** — [arXiv 2505.20315](https://arxiv.org/abs/2505.20315). GRPO with a simple
  execution-correctness reward. Authors report 68.9 on BIRD-dev for the 7B model. *Relevance:* evidence that RL
  with execution reward works for table QA, at multi-GPU-week scale.
- **STaR** — Zelikman et al. 2022 ([arXiv 2203.14465](https://arxiv.org/abs/2203.14465)) and **RFT** — Yuan et al.
  2023 ([arXiv 2308.01825](https://arxiv.org/abs/2308.01825); not re-checked this session). Fine-tune on the
  model's *own* answer-verified samples. *Relevance:* the cheapest form of B1+B2 here, because we have 3000
  references.
- **LIMO** — [arXiv 2502.03387](https://arxiv.org/abs/2502.03387). The authors report strong math reasoning from
  817 curated samples. *Relevance:* small curated SFT sets can move a capable base model; quality over quantity.
- **LoRA Learns Less and Forgets Less** — Biderman et al. 2024, [arXiv 2405.09673](https://arxiv.org/abs/2405.09673).
  LoRA underperforms full fine-tuning on new skills but preserves more base ability. *Relevance:* a LoRA is the
  right risk profile for a model that must generalise to unseen shops.
- **Scaling test-time compute** — Snell et al. 2024, [arXiv 2408.03314](https://arxiv.org/abs/2408.03314). The best
  use of extra inference compute depends on question difficulty; adaptive allocation beats uniform.
  *Relevance:* spend extra samples only on split-vote questions. Our early stop already does the opposite half.
- **Table / data-agent benchmarks.** DA-Code ([EMNLP 2024](https://aclanthology.org/2024.emnlp-main.748)) and
  SemEval-2025 Task 8 DataBench ([overview](https://preview.aclanthology.org/setup/2025.semeval-1.324)). Top
  DataBench systems generated pandas code (around 89% reported by top teams). Our design is in line with them.
- **Qwen3 technical report** — [arXiv 2505.09388](https://arxiv.org/abs/2505.09388). Qwen3-14B is dense with
  14.8B parameters. **Qwen3-Coder** sizes: [github.com/QwenLM/Qwen3-Coder](https://github.com/QwenLM/Qwen3-Coder).
  **Qwen3.5 small models** (0.8B–9B dense, around 2026-03-02, Apache 2.0) come from secondary coverage
  ([MarkTechPost](https://www.marktechpost.com/2026/03/02/alibaba-just-released-qwen-3-5-small-models-a-family-of-0-8b-to-9b-parameters-built-for-on-device-applications/)).
  Verify on the official model card before use.
- **Teacher licensing.** Anthropic's [Commercial Terms](https://www.anthropic.com/legal/commercial-terms) restrict
  using the services "to build a competing product or service, including to train competing AI models" without
  approval. Distilling a Claude teacher into a fine-tuned student is at minimum a legal question. It is not
  a technical one, and it is not ours to wave away.

## 4. Assessment of B1–B5

| Step | Verdict | Why |
|---|---|---|
| **B1** teacher solves ~1000 problems | **Replace by self-sampling (RFT); keep a teacher only for the hard residue, and only if licensing is cleared** | The student already has a correct sample for ~96% of train questions [measured]. A teacher adds labels mainly for the ~4% the student never solves. Open-weights teachers that would be stronger (Qwen3-235B-A22B: ~470 GB in bf16) do not fit a single Colab GPU. A Claude teacher carries the licence risk above. |
| **B2** SFT Qwen3-Coder | **Model is disallowed; do it on Qwen3-14B as a LoRA, as an experiment, not a commitment** | 15B cap. Prompts are 14–24k tokens, so each training example is long and expensive. Overfitting risk to 30 shops is real; must be judged on held-out shops. |
| **B3** TIR / execution feedback / RL | **TIR format: already ours in effect. RL (GRPO): drop before Nov 16** | Arctic-style RL needs many GPU-days of rollouts of 14B over 20k-token prompts. It does not fit 19 days next to Docker work. Execution *feedback* at inference (repair on suspicious output) is cheap and testable. |
| **B4** agent tools | **Add one bounded "inspect" step for split or abstained questions; no general tool zoo** | Agentless / SWE-agent lesson: few well-designed actions. Code already is the universal tool (CodeAct). |
| **B5** compare A/B/C(/D) | **Yes, but on held-out shops, paired, with PA (not accuracy) as the metric** | Accuracy ignores the −1 for wrong answers, which is what abstention and selection fix. |

The plan's implicit premise — "a stronger coder wins" — is not supported by the measurements: generation is
rarely the failure on train. The likely public/private failure modes are reading phrasing, rulebook conventions
and unseen business types. An SFT on train trajectories teaches the train distribution and may not address them.

## 5. Model and teacher/student choices

- **Student: Qwen3-14B** (current). It is the largest dense model under the cap, with a known-good pipeline.
  Keep no-think mode: thinking roughly doubles tokens and earlier runs needed it off to fit the time budget.
- **Candidate alternative: Qwen3.5-9B** [hypothesis]. If it matches 14B within noise on train, it halves
  memory and roughly doubles throughput. That buys more samples and wins time tie-breaks. Cheap to test: one
  inference run on the same 150 questions. Verify the release date and licence on the official card first.
- **Coder variants:** none under 15B in the Qwen3-Coder line, so none can be used.
- **Teacher options, in order of preference:**
  1. **The student itself** with many samples (RFT/STaR). Free of licence issues; verified by train references.
  2. **Open-weights large model** (e.g. Qwen3-235B-A22B, Apache 2.0) used offline at training time only. Under
     the rules the 15B cap applies to the submitted system, but confirm this reading with the organisers. Needs
     multi-GPU hardware we do not have on Colab.
  3. **Claude.** Only with explicit permission covering model training.

## 6. Data-generation and verification pipeline

```
train questions (3000, 30 shops)
   │  split by SHOP: 20 shops → gen pool, 10 shops → held-out eval (never trained on)
   ▼
sample K=12 programs per question with the CURRENT prompt (inference only, Colab)
   ▼
execute each program in the sandbox → normalised answer
   ▼
verify against the reference with the official scorer (datamate.score.is_correct)
   │   unanswerable refs: keep only traces that output "unanswerable" with a reason
   ▼
filter: keep correct traces; drop ones that hit a repair, time out, or read files outside the tables
   │   per question keep ≤2 distinct correct programs (shortest first) to avoid over-weighting easy questions
   │   weight hard questions (k_correct/K ≤ 0.5) up: these carry the learning signal
   ▼
dedupe by normalised code; cap per shop so no shop dominates
   ▼
training JSONL (format below) + manifest (counts per shop, per answer type, per hint topic)
```

Verification rules:
- Only answers that match the reference count.
- Abstention traces are never used as targets.
- Unanswerable targets come only from references typed `unanswerable`.

Contamination guard:
- Never feed public or private questions or their logs into training.
- The held-out shops are fixed before generation and recorded in the manifest.

**Training-data format (one line per example):**

```json
{"id": "q_xxx#s3", "business_id": "biz_118", "split": "train-gen",
 "messages": [
   {"role": "system", "content": "<same system prompt as inference>"},
   {"role": "user", "content": "<same user prompt: question, as_of_date, schema profile, hints, names>"},
   {"role": "assistant", "content": "```python\nm = H.last_week(AS_OF)\nd = L[L.ts.between(*m)]\nans = d.groupby('product_name').qty.sum().idxmax()\n```"}
 ],
 "verify": {"ref_type": "string", "pred": "Cà phê sữa (M)", "correct": true,
            "k_correct": 7, "k_total": 12, "repaired": false, "exec_ms": 210},
 "meta": {"prompt_tokens": 15840, "hint_topics": ["time", "ranking"], "source": "self-sample-e18"}}
```

## 7. SFT and TIR training strategy

- **Method:** LoRA on Qwen3-14B, rank 16–32, on attention + MLP projections. Loss on the assistant program only.
  1–2 epochs. Merge into the weights for vLLM (or serve the LoRA adapter, which vLLM supports).
- **Data size:** a few hundred to ~2k verified traces. LIMO-style curation matters more than count; hard
  questions get the most weight.
- **Long prompts:** 14–24k tokens per example. Options:
  - (a) train on the full prompt (faithful; costly);
  - (b) truncate the schema profile to the columns the program used (cheaper, but creates a train/inference
    mismatch).

  Start with (a) on a small set to measure cost.
- **TIR multi-turn:** only if the inspect loop (§8) helps at inference first. Then train on its *successful*
  2-turn traces (ToRA-style imitation). Do not train a format the inference pipeline does not use.
- **RL (GRPO, execution reward):** defer past Nov 16. Revisit only if RFT shows a gain beyond noise and time remains.
- **Guard rails:**
  - Abstention rate and wrong rate are tracked separately.
  - A model that answers more but is wrong more often is a regression under PA, even if accuracy rises.

## 8. Agent architecture and tool interfaces

```
            question + as_of + shop files
                        │
        ┌───────────────▼────────────────┐
        │ deterministic layer (no LLM)   │ normalise tables · unrecorded / out-of-range → unanswerable
        │ hints: time, topic, money, names│
        └───────────────┬────────────────┘
                        ▼
        ┌────────────────────────────────┐
        │ sampler: Qwen3-14B (LoRA?)      │ K programs, greedy first, exact early stop
        └───────────────┬────────────────┘
                        ▼
        ┌────────────────────────────────┐
        │ executor sandbox (subprocess)   │ timeout · one repair on error
        └───────────────┬────────────────┘
                        ▼
        ┌────────────────────────────────┐   unanimous / strong majority ──► answer
        │ vote + gates                    │
        └───────────────┬────────────────┘
                        │ split vote or abstain (≈13% of public)
                        ▼
        ┌────────────────────────────────┐
        │ NEW: inspect-then-answer turn   │ model sees the competing answers + one
        │ (bounded: 1 extra turn, ≤2 calls)│ inspection result, writes one final program
        └───────────────┬────────────────┘
                        ▼
                 vote again (with the new samples) → answer / abstain
```

**Proposed interaction (illustrative format, not real output):**

```
[user]  Question: "tháng 3 bán dc bao nhiêu ly trà sữa"   as_of 2026-04-02
        Earlier programs disagreed: 412 (3 programs), 1,236 (2 programs).
        You may run ONE inspection program first. Print at most 20 lines.
[assistant]
```python
d = L[L.ts.between(*H.month(2026, 3))]
print(d[d.product_name.str.contains('Trà sữa', case=False)]
      .groupby(['product_name', 'unit']).qty.sum())
```
[observation]
product_name           unit
Trà sữa trân châu      ly      412
Trà sữa (combo 3)      combo   274
[assistant]  The combo holds 3 cups; the question counts cups.
```python
ans = 412 + 274 * 3
```
[observation] 1234
```

The illustration also shows the risk: the model invented "3 cups per combo". A gate should reject a final
answer that no program in the vote produced and that relies on an unstated assumption. Otherwise the inspect
turn just converts abstentions into wrongs. That is why the experiment in §10 measures the wrong rate, not
only the answer rate.

Tool interface rules:
- Code is the only action.
- Printed output is truncated to 20 lines / 2k characters.
- 10 s timeout.
- Read-only tables.
- No file or network access.
- Fixed seed.

## 9. Resource estimates

| Item | Estimate | Basis |
|---|---|---|
| Inference, current, 500 questions × 6 samples | ~35 min on one RTX PRO 6000 (96 GB) | [measured] |
| Private run on 2×5090 (TP=2) with early stop | Well inside 6 h for ~1000 questions | [hypothesis] — the exact size of the private test is unknown; the Docker test must measure it |
| Self-sampling 2400 train questions × 12 | ≈ 28.8k programs ≈ 5–6 h on one RTX PRO 6000, ~3.5 h with early stop off-pool | [hypothesis], scaled from the measured rate |
| LoRA SFT, ~1.5k examples × ~16k tokens ≈ 24M tokens, 2 epochs | ~4–8 GPU-hours on one 80 GB GPU with gradient checkpointing | [hypothesis] — throughput for 14B LoRA at 16k context needs a 50-step timing run before trusting |
| GRPO | Tens of GPU-hours or more | [paper]-scale evidence only; not budgeted |
| Teacher (open 235B) | Multi-GPU node; not available on Colab | — |
| Docker build + test | Image ≈ 30+ GB; one full local dry run, plus one on a rented 2-GPU box if possible | Required regardless |

## 10. Prioritised experiment plan (cheapest high-information first)

All comparisons are paired on the same questions using `compare_runs.py`, with Δ ± σ, and decisions use the
2σ rule. Train evaluation uses **held-out shops** wherever training is involved.

| # | Experiment | Cost | Measure | Supports | Abandon if |
|---|---|---|---|---|---|
| **E0** | ✅ Done: selection vs generation decomposition | 0 | Share of errors with a right sample | — | — |
| **E1** | Pool p21+p22 (12 samples) → threshold k∈{5,6,7}; train curve already shows k4–6 ≈ +0.867 | 0 GPU (p22 running) | Train PA by k; public answered count | 12-sample pooling as the default | Train PA at the chosen k drops > 2σ below 6@3 |
| **E2** | GenSelect-style re-selection on split-vote questions: the model sees the distinct candidate answers and their programs, picks one or abstains | ~1 h Colab | Paired PA on train 150 + wrong rate on the split subset | Selection is the lever (as E0 suggests) | Δ < 2σ, or wrong rate rises |
| **E3** | Inspect-then-answer turn (§8) on split/abstain questions only | ~1–2 h Colab | Same as E2, plus the count of public abstains it converts (count only, no scoring on public) | B4 (tools) | Converts abstains mainly into wrongs on train, or Δ < 2σ |
| **E4** | Qwen3.5-9B swap, same pipeline | ~1 h Colab | Paired PA, time per question | Smaller/faster student | PA lower beyond 2σ |
| **E5** | RFT LoRA: self-samples on 20 shops; evaluate on 10 held-out shops (≥150 questions) vs base | ~10–14 GPU-h incl. generation | Paired PA on held-out shops; abstain and wrong rates separately; determinism re-run | B1+B2 (self as teacher) | Δ < 2σ on held-out shops, or wrong rate up, or re-run differs > 0.01 |
| **E6** | Teacher traces for the residue only (questions with 0/12 correct), if a licence-clean teacher exists | depends | Same as E5 | Teacher adds value beyond self | Gain within noise of E5 |
| **E7** | RL (GRPO, execution reward) | large | — | Only after Nov 16 if at all | — |

**Before any of E2–E6:** build the Docker image and run it end to end (deadline risk, zero score if broken).

Ablations that matter:
- K (6 vs 12 vs adaptive);
- min votes;
- hints on/off for the LoRA model (does training make hints redundant?);
- the LoRA evaluated on held-out shops with *and* without each hint group;
- inspect turn on split-only vs all questions.

## 11. Failure modes and risks

| Risk | Effect | Mitigation |
|---|---|---|
| Docker not ready / OOM on 5090s / > 6 h | Zero score | Build now. Dry run with TP=2, 32k context and the full public set; record wall time. |
| SFT overfits the 30 train shops | Private (new business types) drops while train rises | Held-out-shop evaluation; LoRA; small epochs; keep hints in the prompt. |
| Inspect turn answers more but wrongly | PA falls although "answered" rises | Gate on the wrong rate; require agreement with an earlier sample. |
| Nondeterminism (multi-turn, batch order, LoRA merge) | Fails the ±0.03 re-run check | Fixed seeds; temperature 0 on the extra turn; re-run test inside Docker. |
| Teacher licence (Claude) | Disqualification or legal exposure | Self-distillation or permissive open teacher. |
| Selecting by public LB | Overfits public | Decide on train paired runs. Public is used only for answered counts and the final sanity check. |
| Context overflow (24k → 32k already seen) | Crash or abstain | Keep 32k; measure the longest prompt on private-like shops. |
| Time spent on training instead of rule fixes | Lose the larger, proven gains | Audit-driven fixes have the best measured Δ (+0.107); keep doing them in parallel. |

## 12. Final recommended architecture

Keep the current architecture:
**deterministic layer → Qwen3-14B program sampling → sandbox execution → vote + gates.**

Change it in this order:
1. **Ship it in Docker first.** Nothing else matters if the image fails.
2. **12-sample pooling with exact early stop.** Free gain in stability; the budget allows it.
3. **Spend extra compute only on split-vote questions**, either through a GenSelect re-selection (E2) or a
   bounded inspect turn (E3), whichever wins on train with no rise in wrong answers.
   Reason: E0 shows that most remaining errors are selection errors, and the literature (MBR-exec, GenSelect,
   Snell) says this is where extra inference compute pays.
4. **RFT LoRA (self-distillation) only if E5 beats base on held-out shops by > 2σ.** It needs no teacher, carries
   no licence risk and is verified by references.
5. **No Qwen3-Coder** (rule violation), **no RL before Nov 16**, **no Claude-teacher distillation** without
   explicit permission.

Expected impact (all **[hypothesis]**):
- Steps 2–3: a few points of PA on public, mostly by converting abstains and splits correctly.
- Step 4: uncertain, possibly zero or negative on new business types.
- Continued audit-driven fixes: historically the largest effect.

---

### Sources
- ToRA — https://arxiv.org/abs/2309.17452
- CodeAct — https://arxiv.org/abs/2402.01030
- SWE-agent — https://arxiv.org/abs/2405.15793
- Agentless — https://arxiv.org/abs/2407.01489
- OpenHands — https://arxiv.org/abs/2407.16741
- Self-Debug — https://arxiv.org/abs/2304.05128
- MBR-exec — https://arxiv.org/abs/2204.11454
- Query and Conquer — https://arxiv.org/abs/2503.24364
- AIMO-2 winning solution — https://arxiv.org/abs/2504.16891
- Arctic-Text2SQL-R1 — https://arxiv.org/abs/2505.20315
- STaR — https://arxiv.org/abs/2203.14465 · RFT — https://arxiv.org/abs/2308.01825
- LIMO — https://arxiv.org/abs/2502.03387
- LoRA Learns Less and Forgets Less — https://arxiv.org/abs/2405.09673
- Scaling test-time compute — https://arxiv.org/abs/2408.03314
- DA-Code — https://aclanthology.org/2024.emnlp-main.748
- SemEval-2025 Task 8 overview — https://preview.aclanthology.org/setup/2025.semeval-1.324
- Qwen3 report — https://arxiv.org/abs/2505.09388 · Qwen3-Coder — https://github.com/QwenLM/Qwen3-Coder
- Qwen3.5 small models (secondary) — https://www.marktechpost.com/2026/03/02/alibaba-just-released-qwen-3-5-small-models-a-family-of-0-8b-to-9b-parameters-built-for-on-device-applications/
- Anthropic Commercial Terms — https://www.anthropic.com/legal/commercial-terms
