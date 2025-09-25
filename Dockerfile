FROM python:3.11-slim

WORKDIR /app

# Install system deps
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential curl \
    && rm -rf /var/lib/apt/lists/*

# Install Python deps
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy source
COPY . .

# Expose both FastAPI and Streamlit ports
EXPOSE 8000 8501

# Health check (FastAPI)
HEALTHCHECK --interval=30s --timeout=10s --retries=3 \
    CMD curl -f http://localhost:8000/api/health || exit 1

# Startup script: run FastAPI backend + Streamlit frontend
COPY <<'EOF' /app/start.sh
#!/bin/bash
set -e
# Start FastAPI (background)
uvicorn backend.main:app --host 0.0.0.0 --port 8000 &
# Start Streamlit (foreground)
exec streamlit run frontend/app.py \
    --server.port=8501 \
    --server.address=0.0.0.0 \
    --server.headless=true \
    --browser.gatherUsageStats=false
EOF

RUN chmod +x /app/start.sh
CMD ["/app/start.sh"]
