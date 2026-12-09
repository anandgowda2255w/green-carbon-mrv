FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt
COPY greencarbon greencarbon
COPY config config
COPY data/sample_fields.csv data/sample_fields.csv
COPY data/fixtures data/fixtures
ENV PYTHONUNBUFFERED=1
CMD ["python", "-m", "greencarbon.serve"]
