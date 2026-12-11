FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HUB_ENV_FILE=/home/ham/midcsi/.env
COPY pyproject.toml README.md ./
COPY app ./app
COPY registry ./registry
RUN pip install --no-cache-dir .
EXPOSE 7080
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "7080"]
