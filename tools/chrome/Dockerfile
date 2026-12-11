FROM debian:bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends chromium fonts-noto-cjk fonts-noto-color-emoji ca-certificates && rm -rf /var/lib/apt/lists/*
ENTRYPOINT ["chromium", "--headless", "--no-sandbox", "--disable-gpu", "--no-pdf-header-footer"]
