# Stage 1: build the analytics web app from the workspace lockfile.
FROM node:24-alpine AS web
WORKDIR /src
COPY package.json package-lock.json ./
COPY packages/ui/package.json packages/ui/
COPY apps/analytics/package.json apps/analytics/
RUN npm ci
COPY packages/ui packages/ui
COPY apps/analytics apps/analytics
RUN npm run build -w @lsk/analytics-ui

# Stage 2: the analytics service serves its own build and API from one port.
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv
RUN useradd --uid 10001 --create-home app
COPY libs/ /srv/libs/
RUN pip install --no-cache-dir /srv/libs
COPY services/analytics/requirements.txt /srv/services/analytics/requirements.txt
RUN pip install --no-cache-dir -r /srv/services/analytics/requirements.txt
COPY services/analytics/ /srv/services/analytics/
COPY --from=web /src/apps/analytics/dist /srv/services/analytics/static
WORKDIR /srv/services/analytics
RUN mkdir -p /data && chown -R app:app /data
USER app
EXPOSE 8106
CMD ["uvicorn", "analytics.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8106"]
