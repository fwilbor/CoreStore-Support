# CoreStore Support backend (v0.7 step 8).
#
# One image runs either process:
#
#   the API (the default):
#     uvicorn main:app --host 0.0.0.0 --port $PORT
#   the alert worker:
#     python worker.py
#
# Settings come from the host's environment, never
# from a file in the image. See docs/deployment.md.

FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8000

WORKDIR /app

COPY requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt

COPY *.py business_config.json knowledge_base.json ./

# Not root.
RUN useradd --system --no-create-home corestore

USER corestore

EXPOSE 8000

# One process per container. Rate limits and the AI
# allowance are shared through the database, so
# more containers can be added.
CMD ["sh", "-c", "exec uvicorn main:app --host 0.0.0.0 --port ${PORT}"]
