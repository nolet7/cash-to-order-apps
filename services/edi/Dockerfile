# Stage 1: build the edi web app from the workspace lockfile.
FROM node:24-alpine AS web
WORKDIR /src
COPY package.json package-lock.json ./
COPY packages/ui/package.json packages/ui/
COPY apps/edi/package.json apps/edi/
RUN npm ci
COPY packages/ui packages/ui
COPY apps/edi apps/edi
RUN npm run build -w @lsk/edi-ui

# Stage 2: the edi service serves its own build and API from one port.
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv
RUN useradd --uid 10001 --create-home app
COPY libs/ /srv/libs/
RUN pip install --no-cache-dir /srv/libs
COPY services/edi/requirements.txt /srv/services/edi/requirements.txt
RUN pip install --no-cache-dir -r /srv/services/edi/requirements.txt
COPY services/edi/ /srv/services/edi/
COPY --from=web /src/apps/edi/dist /srv/services/edi/static
WORKDIR /srv/services/edi
RUN mkdir -p /data && chown -R app:app /data
USER app
EXPOSE 8107
CMD ["uvicorn", "edi.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8107"]
