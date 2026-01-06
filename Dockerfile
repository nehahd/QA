FROM python:3.11-slim

WORKDIR /app

# ---- system deps ----
RUN apt-get update && apt-get install -y \
    python3 \
    python3-pip \
    build-essential \
    git \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# ---- python deps ----
COPY requirements.txt .
RUN pip3 install --no-cache-dir \
    --default-timeout=600 \
    --retries=10 \
    -r requirements.txt

# ---- app code ----
COPY . .

EXPOSE 8112

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8112", "--workers", "1"]
