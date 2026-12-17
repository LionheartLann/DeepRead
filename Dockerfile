FROM python:3.12-slim
RUN apt-get update && apt-get install --no-install-recommends -y curl ca-certificates \
    && apt-get clean && find /var/lib/apt/lists -type f -delete \
    && useradd --create-home --uid 10001 reader && install -d -o reader -g reader -m 700 /data
WORKDIR /app
COPY server/*.py server/reading_answer.schema.json server/
COPY modes/*.json modes/
COPY web/index.html web/app.js web/library.js web/style.css web/
COPY LICENSE ./
RUN chmod 0755 server modes web && chmod 0644 server/* modes/* web/* LICENSE
USER reader
ENV PYTHONDONTWRITEBYTECODE=1
EXPOSE 8765 8766
HEALTHCHECK --interval=15s --timeout=4s --start-period=5s CMD curl --fail --silent http://127.0.0.1:8765/healthz || exit 1
ENTRYPOINT ["python", "-m", "server.app", "--container", "--data-dir", "/data", "--host", "0.0.0.0", "--lan-reader-port", "8766"]
