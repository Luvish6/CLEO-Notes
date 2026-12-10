FROM node:22-bookworm-slim AS frontend-build
WORKDIR /build
ENV NEXT_TELEMETRY_DISABLED=1
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --include=dev --no-audit --no-fund
COPY frontend/next.config.mjs frontend/postcss.config.mjs frontend/tsconfig.json ./
COPY frontend/components ./components
COPY frontend/pages ./pages
COPY frontend/styles ./styles
RUN npm run build && test -s out/index.html

FROM python:3.12-slim-trixie
WORKDIR /srv/link-notes
RUN apt-get update \
    && apt-get install -y --no-install-recommends --only-upgrade \
        libc-bin libc6 libssl3t64 openssl openssl-provider-legacy libzstd1 \
    && apt-get purge -y mount \
    && rm -rf /var/lib/apt/lists/* \
    && minimum() { dpkg --compare-versions "$(dpkg-query -W -f='${Version}' "$1")" ge "$2"; } \
    && minimum libc-bin 2.41-12+deb13u6 \
    && minimum libc6 2.41-12+deb13u6 \
    && minimum libssl3t64 3.5.10-1~deb13u1 \
    && minimum openssl 3.5.10-1~deb13u1 \
    && minimum openssl-provider-legacy 3.5.10-1~deb13u1 \
    && minimum libzstd1 1.5.7+dfsg-1+deb13u1
COPY requirements.txt requirements-migration.txt ./
RUN pip install --no-cache-dir -r requirements.txt -r requirements-migration.txt \
    && useradd --create-home --uid 10001 app
COPY app.py metadata.py runtime.py supabase_runtime.py demo.py intelligence.py source_import.py documents.py document_worker.py study.py travel.py ./
COPY migrations ./migrations
COPY static ./static
COPY --from=frontend-build /build/out ./frontend/out
RUN mkdir data && chown app data
USER app
ENV LINK_NOTES_BACKEND=sqlite \
    LINK_NOTES_DB=/srv/link-notes/data/link-notes.sqlite3 \
    LINK_NOTES_ALLOWED_HOSTS=localhost,127.0.0.1
EXPOSE 8000
CMD ["python","-m","uvicorn","app:app","--host","0.0.0.0","--port","8000","--workers","1","--no-proxy-headers"]
