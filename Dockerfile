# syntax=docker/dockerfile:1
FROM python:3.12-slim

# ENV после установки зависимостей — не сбрасывает кэш pip
WORKDIR /app

COPY ./requirements.txt .

# pip ставим без --upgrade (версия из базового образа), зависимости — с кэшем BuildKit
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install -r ./requirements.txt

# ENV ставим ПОСЛЕ pip — изменения здесь больше не трогают слой установки
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONPATH=/app

COPY . .

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]