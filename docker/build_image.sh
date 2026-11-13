#!/usr/bin/env bash
# Build, test and export the submission image on a Colab GPU VM, as root, without a Docker daemon (Colab has none).
# What a `docker build` of ./Dockerfile does is done by hand, with the same base image and the same /code layout:
#   tools  crane (go-containerregistry), a local registry (distribution), skopeo
#   merge  Qwen/Qwen3-14B + LoRA s14o -> merged bf16 weights (solution/scripts/merge_lora.py)
#   base   base image vllm/vllm-openai:v0.10.1.1 unpacked into a root filesystem $R
#   deps   pip install --target /code/pydeps --no-deps inside $R (the image's own Python), NCCL 2.27.3 into /code/nccl
#          (predict.sh preloads it for tensor parallel: the base image's 2.26.2 failed on 2 x RTX 5090), then /code is filled
#   test   the organizers' command, emulated: chroot into $R, no network (own net namespace), GPU driver bound in the way
#          the NVIDIA container toolkit does, $TEST_SPLIT mounted read-only at /data -> $OUT/test_result;
#          TEST_EVERY=k keeps every k-th question, TEST_ENV="K=v ..." is added to the container's environment,
#          TEST_REF=<submission.jsonl> is compared with the answers
#   image  three layers (pydeps, weights, code) appended to the base in a local registry; entrypoint /code/entry.sh,
#          cmd /code/predict.sh
#   export docker-archive tagged zaic2026_datamate_$TEAM:final -> $OUT/zaic2026_datamate_$TEAM.tar.gz + .md5
#   TEAM=<team> TEST_SPLIT=public_test/public_test [STEPS="tools merge base deps test image export"] bash docker/build_image.sh
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT=$(pwd)
TEAM=${TEAM:?set TEAM to the lowercase team name}
BASE=${BASE:-vllm/vllm-openai:v0.10.1.1}
W=${W:-/content/dmimg}; R=$W/rootfs; OUT=${OUT:-/content/dmout}
STEPS=${STEPS:-tools merge base deps test image export}
TAG="zaic2026_datamate_${TEAM}:final"
mkdir -p "$W" "$OUT"
has() { [[ " $STEPS " == *" $1 "* ]]; }
say() { echo "[img] $(date -u +%H:%M:%S) $*"; }
say "disk: $(df -BG --output=avail /content | tail -1) free; steps: $STEPS"

if has tools; then
  cd "$W"
  curl -sSL https://github.com/google/go-containerregistry/releases/download/v0.20.6/go-containerregistry_Linux_x86_64.tar.gz \
      | tar -xz crane && install crane /usr/local/bin/
  curl -sSL https://github.com/distribution/distribution/releases/download/v2.8.3/registry_2.8.3_linux_amd64.tar.gz \
      | tar -xz registry && install registry /usr/local/bin/
  (apt-get -qq update && apt-get -qq install -y skopeo pigz iproute2) >/dev/null 2>&1 || say "apt failed: skopeo/pigz/ip missing"
  crane version; registry --version; skopeo --version || true
  cd "$ROOT"
fi

if has merge; then
  pip install -q -U transformers peft >/dev/null 2>&1
  pip uninstall -y -q torchao >/dev/null 2>&1 || true
  rm -rf "$W/llm"
  python solution/scripts/merge_lora.py --base Qwen/Qwen3-14B --adapter models/adapters/s14o/adapter --out "$W/llm"
  (cd models/adapters/s14o && sha256sum -c SHA256SUMS)
  # transformers 5 rewrites config.json (rope_theta moves into rope_parameters) and the tokenizer files in a form the
  # image's transformers 4 misreads (rope_theta silently falls back to 10000) or rejects: ship Qwen3-14B's own files
  for f in config.json generation_config.json tokenizer.json tokenizer_config.json vocab.json merges.txt; do
    curl -sSfL -o "$W/llm/$f" "https://huggingface.co/Qwen/Qwen3-14B/resolve/main/$f"
  done
  rm -f "$W/llm/chat_template.jinja"
  python3 -c "import json;c=json.load(open('$W/llm/config.json'));assert c['rope_theta']==1000000,c;print('config ok')"
  rm -rf ~/.cache/huggingface/hub/models--Qwen--Qwen3-14B          # 30 GB the image does not need
  say "merged: $(du -sh "$W/llm" | cut -f1)"
fi

if has base; then
  rm -rf "$R"; mkdir -p "$R"
  crane digest "$BASE" | tee "$W/base_digest.txt"
  crane export "$BASE" - | tar -x -C "$R" --numeric-owner
  crane config "$BASE" > "$W/base_config.json"
  say "base rootfs: $(du -sh "$R" | cut -f1)"
fi

if has deps; then
  cp /etc/resolv.conf "$R/etc/resolv.conf"
  chroot "$R" python3 -m pip install -q --no-cache-dir --no-deps --target /code/pydeps \
      python-calamine==0.4.0 pandas==2.3.2 openpyxl==3.1.5 et-xmlfile==2.0.0
  for m in dateutil pytz tzdata; do              # pandas' own dependencies: add only what the base lacks
    chroot "$R" python3 -c "import $m" 2>/dev/null || { p=$m; [ $m = dateutil ] && p=python-dateutil
      chroot "$R" python3 -m pip install -q --no-cache-dir --no-deps --target /code/pydeps "$p"; say "added $p"; }
  done
  rm -rf "$R/code/nccl"
  chroot "$R" python3 -m pip install -q --no-cache-dir --no-deps --target /code/nccl nvidia-nccl-cu12==2.27.3
  mount --rbind /dev "$R/dev"; mount --rbind /proc "$R/proc"     # torch needs /dev/urandom even to import
  chroot "$R" env LD_PRELOAD=/code/nccl/nvidia/nccl/lib/libnccl.so.2 python3 -c "import ctypes, torch
v = ctypes.c_int(); ctypes.CDLL('libnccl.so.2').ncclGetVersion(ctypes.byref(v))
print('preloaded NCCL', v.value, '(torch built with', torch.cuda.nccl.version(), ')'); assert v.value >= 22703"
  chroot "$R" env PYTHONPATH=/code/pydeps python3 -c "import numpy, pandas, python_calamine, openpyxl, openai, vllm
print('versions: python', __import__('sys').version.split()[0], 'numpy', numpy.__version__, 'pandas', pandas.__version__,
      'vllm', vllm.__version__)"
  umount -R "$R/dev" 2>/dev/null || umount -l "$R/dev"; umount -R "$R/proc" || umount -l "$R/proc"
  rm -rf "$R/code/solution" "$R/code/training_code"
  mkdir -p "$R/code/models" "$R/code/training_code"
  cp -r solution "$R/code/solution"; find "$R/code/solution" -name __pycache__ -prune -exec rm -rf {} +
  cp predict.sh "$R/code/predict.sh"; cp docker/entry.sh "$R/code/entry.sh"; cp docker/README.md "$R/code/README.md"
  chmod 755 "$R/code/predict.sh" "$R/code/entry.sh"
  cp -r build/training_code/. "$R/code/training_code/"; cp -r models/adapters/s14o "$R/code/training_code/adapter_s14o"
  cp build/BUILD_INFO.json "$R/code/BUILD_INFO.json"
  [ -d "$W/llm" ] && { rm -rf "$R/code/models/llm"; mv "$W/llm" "$R/code/models/llm"; }
  python solution/scripts/merge_lora.py --count "$R/code/models/llm"
  for t in curl bash python3; do chroot "$R" sh -c "command -v $t" >/dev/null || { say "MISSING in image: $t"; exit 1; }; done
  # every way of starting the container must reach a shell (docker run IMAGE /bin/bash, IMAGE bash -c ...)
  for a in "/bin/bash -c true" "bash -c true" "sh -c true"; do
    chroot "$R" /code/entry.sh $a || { say "entrypoint fails on: $a"; exit 1; }; done
fi

if has test; then
  # the NVIDIA container toolkit's job: driver libraries + nvidia-smi + device nodes inside the container
  NV=/usr/lib64-nvidia                                     # Colab's driver libraries (its LD_LIBRARY_PATH)
  [ -e "$NV/libcuda.so.1" ] || NV=$(dirname "$(ldconfig -p | grep -m1 'libcuda.so.1 ' | awk '{print $NF}')")
  [ -e "$NV/libcuda.so.1" ] || { say "no host libcuda.so.1"; exit 1; }
  mkdir -p "$R/usr/local/nvidia/lib64" "$R/data" "$R/result" "$R/proc" "$R/sys" "$R/dev"
  mount --bind "$NV" "$R/usr/local/nvidia/lib64"
  cp "$(command -v nvidia-smi)" "$R/usr/local/bin/nvidia-smi"
  rm -rf "$OUT/test_result"; mkdir -p "$OUT/test_result"
  SPLIT="$ROOT/$TEST_SPLIT"
  if [ "${TEST_EVERY:-1}" -gt 1 ]; then
    S=$W/test_split; rm -rf "$S"; mkdir -p "$S"; cp -r "$SPLIT"/. "$S"/
    awk -v k="$TEST_EVERY" 'NR % k == 1' "$SPLIT/questions.jsonl" > "$S/questions.jsonl"; SPLIT=$S
  fi
  mount --bind "$SPLIT" "$R/data"; mount -o remount,bind,ro "$R/data"
  mount --bind "$OUT/test_result" "$R/result"
  mount --rbind /dev "$R/dev"; mount --rbind /proc "$R/proc"; mount --rbind /sys "$R/sys"
  # the image's environment (its config Env, as docker run sets it) + the toolkit's driver path, then the command
  python3 - "$W/base_config.json" ${TEST_ENV:-} > "$R/tmp/container_run.sh" <<'EOF'
import json, shlex, sys
env = dict(e.split("=", 1) for e in json.load(open(sys.argv[1]))["config"].get("Env", []))
env["LD_LIBRARY_PATH"] = "/usr/local/nvidia/lib64" + (":" + env["LD_LIBRARY_PATH"] if env.get("LD_LIBRARY_PATH") else "")
for k, v in env.items():
    print(f"export {k}={shlex.quote(v)}")
# Colab forbids a network namespace (no CAP_NET_ADMIN to raise lo), so "no network" is approximated: every HTTP client
# that honours the proxy variables (requests, httpx, urllib, huggingface_hub) fails on a dead proxy, 127.0.0.1 excepted
for kv in sys.argv[2:]:                                     # TEST_ENV
    k, v = kv.split("=", 1)
    print(f"export {k}={shlex.quote(v)}")
for k in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy", "ALL_PROXY"):
    print(f"export {k}=http://127.0.0.1:9")
print("export NO_PROXY=127.0.0.1,localhost no_proxy=127.0.0.1,localhost")
print("cd /code && exec /code/entry.sh /code/predict.sh")   # entrypoint + cmd, as `docker run IMAGE`
EOF
  say "test: chroot with a dead proxy, $(wc -l < "$SPLIT/questions.jsonl") questions, env: ${TEST_ENV:-none}"
  set +e
  chroot "$R" env -i bash /tmp/container_run.sh 2>&1 | tail -25
  rc=${PIPESTATUS[0]}
  set -e
  for m in dev sys proc data result usr/local/nvidia/lib64; do umount -R "$R/$m" 2>/dev/null || umount -l "$R/$m" || true; done
  rm -f "$R/usr/local/bin/nvidia-smi"; rm -rf "$R/tmp/datamate_cache"
  find "$R/code/solution" -name __pycache__ -prune -exec rm -rf {} +
  say "test exit $rc, $(wc -l < "$OUT/test_result/submission.jsonl") answers"
  grep -v '^\[[0-9]' "$OUT/test_result/logs/_predict.log" || true
  if [ -n "${TEST_REF:-}" ]; then
    python3 - "$OUT/test_result/submission.jsonl" "$ROOT/$TEST_REF" <<'EOF'
import json, sys
load = lambda p: {r["id"]: r for r in map(json.loads, open(p, encoding="utf-8"))}
got, ref = load(sys.argv[1]), load(sys.argv[2])
same = sum(got[i] == ref.get(i) for i in got)
ab = lambda d: sum(d[i]["type"] == "abstain" for i in got if i in d)
print(f"[img] test vs reference: {same}/{len(got)} identical; abstain {ab(got)} here, {ab(ref)} in the reference")
EOF
  fi
  [ "$rc" = 0 ] || exit "$rc"
fi

if has image; then
  cat > "$W/registry.yml" <<EOF
version: 0.1
storage: {filesystem: {rootdirectory: $W/regdata}, delete: {enabled: true}}
http: {addr: 127.0.0.1:5000}
EOF
  registry serve "$W/registry.yml" > "$W/registry.log" 2>&1 &
  sleep 3
  T=$W/layers; rm -rf "$T"; mkdir -p "$T"
  tar -C "$R" --numeric-owner --owner=0 --group=0 -cf "$T/1_pydeps.tar" code/pydeps code/nccl
  tar -C "$R" --numeric-owner --owner=0 --group=0 -cf "$T/2_llm.tar" code/models/llm
  tar -C "$R" --numeric-owner --owner=0 --group=0 --exclude=__pycache__ -cf "$T/3_code.tar" \
      code/training_code code/solution code/README.md code/BUILD_INFO.json code/predict.sh code/entry.sh
  say "layers: $(du -sh "$T"/* | tr '\n' ' ')"
  IMG=localhost:5000/datamate:final
  crane append --insecure -b "${BASE%%:*}@$(cat "$W/base_digest.txt")" -f "$T/1_pydeps.tar" -f "$T/2_llm.tar" -f "$T/3_code.tar" -t "$IMG"
  crane mutate --insecure "$IMG" --entrypoint /code/entry.sh --cmd /code/predict.sh --workdir /code -t "$IMG"
  rm -rf "$T"
  crane config --insecure "$IMG" | python3 -c "import json,sys;c=json.load(sys.stdin)['config'];print('entry',c.get('Entrypoint'),'cmd',c.get('Cmd'),'wd',c.get('WorkingDir'))"
  crane manifest --insecure "$IMG" | python3 -c "import json,sys;m=json.load(sys.stdin);print(len(m['layers']),'layers',round(sum(l['size'] for l in m['layers'])/1e9,1),'GB compressed')"
fi

if has export; then
  pgrep -x registry >/dev/null || { registry serve "$W/registry.yml" > "$W/registry.log" 2>&1 & sleep 3; }
  rm -rf "$R"                                          # free its 50 GB before writing the archive
  A="$OUT/zaic2026_datamate_${TEAM}.tar"
  rm -f "$A" "$A.gz"
  skopeo copy --src-tls-verify=false "docker://localhost:5000/datamate:final" "docker-archive:$A:$TAG"
  tar -xOf "$A" manifest.json | python3 -c "import json,sys;m=json.load(sys.stdin)[0];print('archive tags',m['RepoTags'],len(m['Layers']),'layers')"
  say "archive (uncompressed, guideline cap 100 GB): $(stat -c %s "$A") bytes"
  pigz -p "$(nproc)" "$A"
  (cd "$OUT" && md5sum "$(basename "$A").gz" > "$(basename "$A").gz.md5" && cat "$(basename "$A").gz.md5")
  say "done: $(ls -la "$OUT")"
fi
