FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8080

WORKDIR /app

COPY pyproject.toml README.md ./
COPY meeting_copilot ./meeting_copilot
COPY deploy ./deploy
COPY eval ./eval

RUN pip install --no-cache-dir .

EXPOSE 8080

CMD ["uvicorn", "meeting_copilot.server:api", "--host", "0.0.0.0", "--port", "8080"]
