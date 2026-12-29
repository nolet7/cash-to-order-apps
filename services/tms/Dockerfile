# Stage 1: build the transport web app from the workspace lockfile.
FROM node:24-alpine AS web
WORKDIR /src
COPY package.json package-lock.json ./
COPY packages/ui/package.json packages/ui/
COPY apps/tms/package.json apps/tms/
RUN npm ci
COPY packages/ui packages/ui
COPY apps/tms apps/tms
RUN npm run build -w @lsk/tms-ui

# Stage 2: the TMS service serves its own build and API from one port.
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv
RUN useradd --uid 10001 --create-home app
COPY libs/ /srv/libs/
RUN pip install --no-cache-dir /srv/libs
COPY services/tms/requirements.txt /srv/services/tms/requirements.txt
RUN pip install --no-cache-dir -r /srv/services/tms/requirements.txt
COPY services/tms/ /srv/services/tms/
COPY --from=web /src/apps/tms/dist /srv/services/tms/static
WORKDIR /srv/services/tms
RUN mkdir -p /data && chown -R app:app /data
USER app
EXPOSE 8103
CMD ["uvicorn", "tms.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8103"]
