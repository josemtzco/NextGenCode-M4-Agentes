# Imagen del HR Assistant (spec/04-production.md, punto 5; ADR 0012).
FROM python:3.12-slim

# Sin archivos .pyc y con la salida sin búfer, para que el log JSON salga al momento
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /srv/product

# Primero las dependencias, para aprovechar la caché de capas de Docker
COPY requirements.txt .
RUN pip install -r requirements.txt

# Usuario sin privilegios: el proceso nunca corre como root
RUN useradd --create-home --uid 10001 appuser

COPY --chown=appuser:appuser . .

USER appuser

EXPOSE 8000

# Forma de shell para expandir PORT (Render lo define); exec deja a uvicorn como PID 1
CMD exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}
