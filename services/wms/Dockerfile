# Stage 1: build the warehouse web app from the workspace lockfile.
FROM node:24-alpine AS web
WORKDIR /src
COPY package.json package-lock.json ./
COPY packages/ui/package.json packages/ui/
COPY apps/wms/package.json apps/wms/
RUN npm ci
COPY packages/ui packages/ui
COPY apps/wms apps/wms
RUN npm run build -w @lsk/wms-ui

# Stage 2: the WMS service serves its own build and API from one port.
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv
RUN useradd --uid 10001 --create-home app
COPY libs/ /srv/libs/
RUN pip install --no-cache-dir /srv/libs
COPY services/wms/requirements.txt /srv/services/wms/requirements.txt
RUN pip install --no-cache-dir -r /srv/services/wms/requirements.txt
COPY services/wms/ /srv/services/wms/
COPY --from=web /src/apps/wms/dist /srv/services/wms/static
WORKDIR /srv/services/wms
RUN mkdir -p /data && chown -R app:app /data
USER app
EXPOSE 8102
CMD ["uvicorn", "wms.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8102"]
