# Stage 1: build the CRM web app from the workspace lockfile.
FROM node:24-alpine AS web
WORKDIR /src
COPY package.json package-lock.json ./
COPY packages/ui/package.json packages/ui/
COPY apps/crm/package.json apps/crm/
RUN npm ci
COPY packages/ui packages/ui
COPY apps/crm apps/crm
RUN npm run build -w @lsk/crm-ui

# Stage 2: the CRM service serves its own build and API from one port.
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv
RUN useradd --uid 10001 --create-home app
COPY libs/ /srv/libs/
RUN pip install --no-cache-dir /srv/libs
COPY services/crm/requirements.txt /srv/services/crm/requirements.txt
RUN pip install --no-cache-dir -r /srv/services/crm/requirements.txt
COPY services/crm/ /srv/services/crm/
COPY --from=web /src/apps/crm/dist /srv/services/crm/static
WORKDIR /srv/services/crm
RUN mkdir -p /data && chown -R app:app /data
USER app
EXPOSE 8104
CMD ["uvicorn", "crm.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8104"]
