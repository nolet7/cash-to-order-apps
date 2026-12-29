FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv
RUN useradd --uid 10001 --create-home app
COPY libs/ /srv/libs/
RUN pip install --no-cache-dir /srv/libs
COPY services/erp/requirements.txt /srv/services/erp/requirements.txt
RUN pip install --no-cache-dir -r /srv/services/erp/requirements.txt
COPY services/erp/ /srv/services/erp/
WORKDIR /srv/services/erp
USER app
EXPOSE 8101
CMD ["uvicorn", "erp.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8101"]
