FROM python:3.12-slim
WORKDIR /srv/link-notes
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home --uid 10001 app
COPY app.py metadata.py runtime.py supabase_runtime.py demo.py intelligence.py source_import.py documents.py document_worker.py study.py travel.py ./
COPY migrations ./migrations
COPY static ./static
RUN mkdir data && chown app data
USER app
ENV LINK_NOTES_DB=/srv/link-notes/data/link-notes.sqlite3
EXPOSE 8000
CMD ["python","-m","uvicorn","app:app","--host","0.0.0.0","--port","8000","--workers","1"]
