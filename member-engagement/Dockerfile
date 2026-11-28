# If the wizard generated a different FROM line, keep the wizard's line.
FROM ghcr.io/laude-institute/t-bench/ubuntu-24-04:latest

RUN apt-get update && apt-get install -y python3 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY wearable_data.csv /app/wearable_data.csv
COPY members.json /app/members.json
