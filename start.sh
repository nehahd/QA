#!/bin/sh
set -e

MODEL_DIR=/app/models
MODEL_FILE=llama-3-8b-instruct.Q4_K_M.gguf
MODEL_PATH=$MODEL_DIR/$MODEL_FILE

MODEL_URL="https://huggingface.co/PawanKrd/Meta-Llama-3-8B-Instruct-GGUF/resolve/main/$MODEL_FILE"

mkdir -p $MODEL_DIR

if [ ! -f "$MODEL_PATH" ]; then
  echo "⬇️ Downloading model..."

  if [ -z "$HF_TOKEN" ]; then
    curl -L "$MODEL_URL" -o "$MODEL_PATH"
  else
    curl -L \
      -H "Authorization: Bearer $HF_TOKEN" \
      "$MODEL_URL" -o "$MODEL_PATH"
  fi
else
  echo "✅ Model already exists"
fi

echo "🚀 Starting app..."
exec python main.py
