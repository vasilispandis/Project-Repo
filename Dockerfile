FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app \
    HOST=0.0.0.0 \
    PUBLIC_APP=1

WORKDIR /app

RUN pip install --no-cache-dir "pydantic>=2.9,<3"

COPY project ./project
COPY app ./app
COPY data/corpus ./data/corpus

RUN mkdir -p /app/artifacts

EXPOSE 10000
CMD ["python", "-m", "app.server"]
