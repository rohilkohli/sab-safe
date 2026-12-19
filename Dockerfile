FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DS_DATA_DIR=/tmp/sabsafe_data

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY web ./web
COPY scripts/make_sample_images.py ./scripts/make_sample_images.py

RUN mkdir -p /tmp/sabsafe_data && \
    ([ -f web/samples/fashion-corner_baseline.jpg ] || python scripts/make_sample_images.py)

EXPOSE 8080
CMD ["sh", "-c", "exec uvicorn app.main:app_factory --factory --host 0.0.0.0 --port ${PORT:-8080}"]
