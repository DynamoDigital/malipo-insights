FROM python:3.12-slim

WORKDIR /app

# Install deps first for layer caching.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY cluster_items.py .

# One-shot job: run the clusterer, write back, exit.
CMD ["python", "-u", "cluster_items.py"]
