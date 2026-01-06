FROM python:3.11-slim

WORKDIR /app

# ---- system deps ----
RUN apt-get update && apt-get install -y \
    curl \
    git \
    build-essential \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# ---- python deps ----
COPY requirements.txt .
RUN pip install --no-cache-dir --default-timeout=600 --retries=10 -r requirements.txt

# ---- app code ----
COPY . /app
RUN chmod +x /app/start.sh

# ---- entrypoint ----
CMD ["/app/start.sh"]
