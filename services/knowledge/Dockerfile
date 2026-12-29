# Stage 1: build the knowledge web app from the workspace lockfile.
FROM node:24-alpine AS web
WORKDIR /src
COPY package.json package-lock.json ./
COPY packages/ui/package.json packages/ui/
COPY apps/knowledge/package.json apps/knowledge/
RUN npm ci
COPY packages/ui packages/ui
COPY apps/knowledge apps/knowledge
RUN npm run build -w @lsk/knowledge-ui

# Stage 2: the knowledge service serves its own build and API from one port.
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv
RUN useradd --uid 10001 --create-home app
COPY libs/ /srv/libs/
RUN pip install --no-cache-dir /srv/libs
COPY services/knowledge/requirements.txt /srv/services/knowledge/requirements.txt
RUN pip install --no-cache-dir -r /srv/services/knowledge/requirements.txt
COPY services/knowledge/ /srv/services/knowledge/
COPY --from=web /src/apps/knowledge/dist /srv/services/knowledge/static
WORKDIR /srv/services/knowledge
RUN mkdir -p /data && chown -R app:app /data
USER app
EXPOSE 8105
CMD ["uvicorn", "knowledge.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8105"]
