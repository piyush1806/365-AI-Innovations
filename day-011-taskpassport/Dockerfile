FROM python:3.12-slim

WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir ".[api]" \
 && useradd --create-home --uid 10001 appuser
USER appuser

EXPOSE 8011
# Set TASKPASSPORT_SECRET in the environment; never bake it into the image.
CMD ["uvicorn", "taskpassport.api:app", "--host", "0.0.0.0", "--port", "8011"]
