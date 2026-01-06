FROM python:3.11-slim

WORKDIR /app

<<<<<<< HEAD
RUN apt-get update && apt-get install -y curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY start.sh /app/start.sh
COPY . /app

RUN chmod +x /app/start.sh

CMD ["/app/start.sh"]
=======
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
>>>>>>> 286c72ca37c0707b8bb41ec5bf8cdb29d04476bf
