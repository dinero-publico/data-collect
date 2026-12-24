# Imagen de la recolección. Se construye desde la raíz del repo:
#   docker build -f deploy/Dockerfile -t recoleccion .
#   docker run --rm -v "$PWD/originales:/originales" recoleccion pge
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 ORIGINALES=/originales
RUN pip install --no-cache-dir "requests>=2.31" "beautifulsoup4>=4.12"
WORKDIR /app
COPY recoleccion/ recoleccion/
RUN useradd --uid 10001 --no-create-home recoleccion && install -d -o 10001 /originales
USER 10001
ENTRYPOINT ["python", "-m", "recoleccion"]
CMD ["--help"]
