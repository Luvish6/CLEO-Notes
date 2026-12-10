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

FROM python:3.12-slim
WORKDIR /srv/link-notes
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
