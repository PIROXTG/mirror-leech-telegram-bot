#!/usr/bin/env bash
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive

IMAGE_NAME="mltb"
CONTAINER_NAME="mltb_container"

cd "$(dirname "$(readlink -f "$0")")"

echo "🔧 Updating system..."
apt-get update -y

echo "🐍 Installing base packages..."
apt-get install -y python3 python3-pip ca-certificates curl gnupg lsb-release git

echo "🐳 Installing Docker..."
if ! command -v docker >/dev/null 2>&1; then
    curl -fsSL https://get.docker.com -o /tmp/get-docker.sh
    sh /tmp/get-docker.sh
fi

echo "🚀 Starting Docker..."
systemctl enable docker
systemctl start docker

echo "📦 Installing Python CLI dependencies (if present)..."
if [ -f requirements-cli.txt ]; then
    pip3 install --break-system-packages -r requirements-cli.txt 2>/dev/null \
      || pip3 install -r requirements-cli.txt
fi

echo "🔎 Checking config..."
if [ ! -f config.py ]; then
    echo "❌ config.py not found in $(pwd)."
    echo "   Run: cp config_sample.py config.py && nano config.py"
    echo "   (fill BOT_TOKEN, OWNER_ID, TELEGRAM_API, TELEGRAM_HASH, DATABASE_URL etc.)"
    exit 1
fi

echo "🏗 Building Docker image..."
docker build . -t "$IMAGE_NAME"

echo "🛑 Removing old container (if any)..."
docker rm -f "$CONTAINER_NAME" 2>/dev/null || true

echo "▶️ Running Docker container..."
docker run -d \
  --name "$CONTAINER_NAME" \
  -p 80:80 \
  -p 8080:8080 \
  --restart unless-stopped \
  "$IMAGE_NAME"

echo "✅ DONE! Bot is running."
echo "📜 Logs: docker logs -f $CONTAINER_NAME"
