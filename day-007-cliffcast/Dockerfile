FROM python:3.12-slim
WORKDIR /app
COPY . .
RUN pip install --no-cache-dir ".[api]"
EXPOSE 8000
CMD ["uvicorn", "cliffcast.api:app", "--host", "0.0.0.0", "--port", "8000"]
