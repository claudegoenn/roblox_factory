# Always-on factory image. Built and started by deploy/setup_vps.sh (or: docker compose up -d --build)
FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 TZ=Europe/Berlin
RUN apt-get update && apt-get install -y --no-install-recommends \
        ffmpeg libcairo2-dev pkg-config gcc espeak-ng fontconfig fonts-dejavu tzdata ca-certificates \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
# bundled subtitle font (Fredoka, OFL licence)
RUN mkdir -p /usr/share/fonts/truetype/factory && cp assets/fonts/*.ttf /usr/share/fonts/truetype/factory/ && fc-cache -f
# the Kokoro voice model (~350 MB) downloads into /app/models on first run (kept in a volume)
HEALTHCHECK --interval=10m --timeout=20s --start-period=30m \
  CMD python -c "import os,time,sys; p='/app/data/heartbeat'; sys.exit(0 if os.path.exists(p) and time.time()-float(open(p).read())<5400 else 1)"
CMD ["python", "scheduler.py"]
