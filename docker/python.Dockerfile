# One image for the Python services: plant simulator, HMI and the test runner.
FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY pyproject.toml ./
COPY cell/ cell/
COPY tests/ tests/
COPY bench/ bench/
# the ST source is read by the I/O map consistency test
COPY plc/st/ plc/st/

ENV PYTHONPATH=/app \
    PYTHONUNBUFFERED=1
