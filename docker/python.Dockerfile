# One image for the Python services: plant simulator, HMI and the test runner.
FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY pyproject.toml ./
COPY cell/ cell/
COPY tests/ tests/
COPY bench/ bench/
COPY tools/ tools/
COPY docs/io_map.md docs/io_map.md
# the ST and LD sources are read by the I/O map and ladder consistency tests
COPY plc/st/ plc/st/
COPY plc/ld/ plc/ld/

ENV PYTHONPATH=/app \
    PYTHONUNBUFFERED=1
