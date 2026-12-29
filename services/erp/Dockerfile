# Stage 1: build the ERP web app from the workspace lockfile.
FROM node:24-alpine AS web
WORKDIR /src
COPY package.json package-lock.json ./
COPY packages/ui/package.json packages/ui/
COPY apps/erp/package.json apps/erp/
RUN npm ci
COPY packages/ui packages/ui
COPY apps/erp apps/erp
RUN npm run build -w @lsk/erp-ui

# Stage 2: the ERP service serves its own build and API from one port.
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv
RUN useradd --uid 10001 --create-home app
COPY libs/ /srv/libs/
RUN pip install --no-cache-dir /srv/libs
COPY services/erp/requirements.txt /srv/services/erp/requirements.txt
RUN pip install --no-cache-dir -r /srv/services/erp/requirements.txt
COPY services/erp/ /srv/services/erp/
COPY --from=web /src/apps/erp/dist /srv/services/erp/static
WORKDIR /srv/services/erp
RUN mkdir -p /data && chown -R app:app /data
USER app
EXPOSE 8101
CMD ["uvicorn", "erp.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8101"]
