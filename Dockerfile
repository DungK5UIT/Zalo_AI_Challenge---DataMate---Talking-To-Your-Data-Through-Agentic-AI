# DataMate solution image. Base: vLLM OpenAI server built for CUDA 12.8 (Blackwell / RTX 5090).
# Replace the base with the one named in the organizers' Docker guideline if it differs.
#   docker build --build-arg MODEL_SRC=models/llm -t datamate .
#   docker run --gpus all --network none -v <test>:/data:ro -v <out>:/result datamate
FROM vllm/vllm-openai:v0.10.1.1

ARG MODEL_SRC=models/llm
WORKDIR /app
RUN pip install --no-cache-dir python-calamine==0.4.0 openai "pandas==2.3.2" openpyxl  # pandas 3 leaves money columns as text
# Weights are prepared once on the build machine and copied in (no network at run time):
#   base model: solution/scripts/download_model.sh; fine-tuned student: solution/scripts/merge_lora.py merges the
#   LoRA adapter into the base weights (vLLM then serves plain weights) and prints the parameter count (<= 15B).
COPY ${MODEL_SRC} /models/llm
COPY solution /app/solution
COPY predict.sh /app/predict.sh
RUN chmod +x /app/predict.sh

ENTRYPOINT []
CMD ["bash", "/app/predict.sh"]
