FROM python:3.11-slim

WORKDIR /app

RUN apt-get update && apt-get install -y curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY start.sh /app/start.sh
COPY . /app

RUN chmod +x /app/start.sh

CMD ["/app/start.sh"]
