FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --uid 10001 --no-create-home app
COPY services ./services
USER 10001
# The compose file picks the service with `command:`.
CMD ["uvicorn", "services.claims_api.app:app", "--host", "0.0.0.0", "--port", "8000"]
