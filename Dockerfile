# DataMate solution image, Zalo AI Challenge 2026 (track DataMate). Layout and run command follow the organizers'
# Docker guideline: code, weights and predict.sh under /code; the split is mounted read-only at /data; answers and
# per-question logs go to /result.
#   docker run --rm --gpus '"device=0,1"' --network none --shm-size=16g --entrypoint bash \
#       -v <split>:/data:ro -v <out>:/result zaic2026_datamate_<team>:final /code/predict.sh
#
# Base: vllm/vllm-openai:v0.10.1.1, the image the guideline suggests. It is built for CUDA 12.8, so it runs on the
# reference machine's driver (Rule 7: CUDA >= 12.8). Newer vLLM images need CUDA 12.9 (v0.32.0-cu129) or 13.0 (v0.33.0).
#
# The build/ inputs are prepared by docker/build_image.sh (it also builds the same image without a Docker daemon):
#   build/pydeps         pip install --target, --no-deps: python-calamine 0.4.0, pandas 2.3.2, openpyxl, et-xmlfile
#   build/nccl           pip install --target, --no-deps: nvidia-nccl-cu12 2.27.3 (preloaded by predict.sh for tensor parallel)
#   build/llm            Qwen/Qwen3-14B with the LoRA adapter s14o merged in (solution/scripts/merge_lora.py), 14.77B params
#   build/training_code  training scripts, teacher runs, adapter s14o (see /code/README.md)
#   build/BUILD_INFO.json  git commit of the code
FROM vllm/vllm-openai:v0.10.1.1
COPY build/pydeps /code/pydeps
COPY build/nccl /code/nccl
COPY build/llm /code/models/llm
COPY build/training_code /code/training_code
COPY solution /code/solution
COPY docker/README.md /code/README.md
COPY build/BUILD_INFO.json /code/BUILD_INFO.json
COPY predict.sh /code/predict.sh
COPY docker/entry.sh /code/entry.sh
RUN chmod 755 /code/predict.sh /code/entry.sh
WORKDIR /code
# Every runtime setting (offline flags, PYTHONPATH, NCCL) is exported by predict.sh itself.
ENTRYPOINT ["/code/entry.sh"]
CMD ["/code/predict.sh"]
