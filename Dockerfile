FROM debian:bookworm-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
      bash git curl ca-certificates python3 procps \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY start.sh app.py oomguard.py cgshim.py /app/

RUN chmod +x /app/start.sh /app/cgshim.py \
 && for c in free nproc uptime top df lscpu; do ln -sf /app/cgshim.py /usr/local/bin/$c; done

ENV PORT=10000 TZ=Asia/Kolkata
EXPOSE 10000
CMD ["/app/start.sh"]
