# DataMate solution image. Base: vLLM OpenAI server built for CUDA 12.8 (Blackwell / RTX 5090).
# Replace the base with the one named in the organizers' Docker guideline if it differs.
#   docker build --build-arg MODEL_SRC=models/llm -t datamate .
#   docker run --gpus all --network none -v <test>:/data:ro -v <out>:/result datamate
FROM vllm/vllm-openai:v0.10.1.1

ARG MODEL_SRC=models/llm
WORKDIR /app
RUN pip install --no-cache-dir python-calamine==0.4.0 openai pandas openpyxl
# Weights are downloaded once on the build machine (solution/scripts/download_model.sh) and copied in: no network at run time.
COPY ${MODEL_SRC} /models/llm
COPY solution /app/solution
COPY predict.sh /app/predict.sh
RUN chmod +x /app/predict.sh

ENTRYPOINT []
CMD ["bash", "/app/predict.sh"]
