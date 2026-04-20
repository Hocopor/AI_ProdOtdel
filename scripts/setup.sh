#!/bin/bash
# ============================================================
# Promo Dept — Первоначальная настройка на VPS
# Запускай: sudo bash setup.sh
# ============================================================

set -e
echo "=== Promo Dept Setup ==="

# --- 1. Системные зависимости ---
echo "[1/7] Обновляем систему..."
apt-get update && apt-get upgrade -y
apt-get install -y curl wget git openssl python3-pip

# --- 2. Docker ---
echo "[2/7] Устанавливаем Docker..."
if ! command -v docker &> /dev/null; then
    curl -fsSL https://get.docker.com | sh
    systemctl enable docker
    systemctl start docker
fi

if ! command -v docker-compose &> /dev/null; then
    curl -L "https://github.com/docker/compose/releases/latest/download/docker-compose-$(uname -s)-$(uname -m)" \
        -o /usr/local/bin/docker-compose
    chmod +x /usr/local/bin/docker-compose
fi
echo "Docker: OK"

# --- 3. Генерируем секреты ---
echo "[3/7] Генерируем секреты..."
SECRET_KEY=$(openssl rand -hex 32)
ENCRYPTION_KEY=$(openssl rand -hex 16)  # 32 символа = 16 байт hex
POSTGRES_PASSWORD=$(openssl rand -hex 24)
REDIS_PASSWORD=$(openssl rand -hex 24)

# --- 4. Создаём .env ---
echo "[4/7] Создаём .env..."
if [ ! -f .env ]; then
    cp .env.example .env
    sed -i "s/REPLACE_WITH_STRONG_PASSWORD/$POSTGRES_PASSWORD/g" .env
    sed -i "s/REPLACE_WITH_64_RANDOM_CHARS/$SECRET_KEY/g" .env
    sed -i "s/REPLACE_WITH_32_RANDOM_CHARS/$ENCRYPTION_KEY/g" .env

    # Redis password — нужно заменить все вхождения
    sed -i "s/REDIS_PASSWORD=REPLACE_WITH_STRONG_PASSWORD/REDIS_PASSWORD=$REDIS_PASSWORD/g" .env
    sed -i "s/:REPLACE_WITH_STRONG_PASSWORD@redis/:$REDIS_PASSWORD@redis/g" .env

    echo ""
    echo ">>> .env создан. ОБЯЗАТЕЛЬНО заполни вручную:"
    echo "    - ADMIN_PASSWORD"
    echo "    - DEEPSEEK_API_KEY"
    echo "    - CODEX_CLIENT_ID, CODEX_CLIENT_SECRET, CODEX_REFRESH_TOKEN"
    echo "    - CLOUDFLARE_TUNNEL_TOKEN"
    echo "    - DOMAIN"
    echo "    - VK_NOTIFY_GROUP_TOKEN, VK_OWNER_USER_ID"
    echo "    - SORA_EMAIL, SORA_PASSWORD"
    echo ""
else
    echo ".env уже существует, пропускаем"
fi

# --- 5. Настройка firewall ---
echo "[5/7] Настраиваем firewall..."
if command -v ufw &> /dev/null; then
    ufw default deny incoming
    ufw default allow outgoing
    ufw allow ssh
    # НЕ открываем 80 и 443 — всё через Cloudflare Tunnel
    ufw --force enable
    echo "UFW: настроен (только SSH открыт)"
fi

# --- 6. Настройка swap (если мало RAM) ---
echo "[6/7] Проверяем swap..."
TOTAL_RAM=$(free -m | awk '/^Mem:/{print $2}')
if [ "$TOTAL_RAM" -lt 4096 ] && [ ! -f /swapfile ]; then
    echo "RAM < 4GB, создаём swap 2GB..."
    fallocate -l 2G /swapfile
    chmod 600 /swapfile
    mkswap /swapfile
    swapon /swapfile
    echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

# --- 7. Настройка автозапуска ---
echo "[7/7] Настраиваем автозапуск..."
cat > /etc/systemd/system/promo-dept.service << EOF
[Unit]
Description=Promo Dept
Requires=docker.service
After=docker.service

[Service]
WorkingDirectory=$(pwd)
ExecStart=/usr/local/bin/docker-compose up
ExecStop=/usr/local/bin/docker-compose down
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable promo-dept

echo ""
echo "==================================="
echo "НАСТРОЙКА ЗАВЕРШЕНА!"
echo "==================================="
echo ""
echo "Следующие шаги:"
echo "1. Отредактируй .env: nano .env"
echo "2. Запусти: docker-compose up -d"
echo "3. Проверь логи: docker-compose logs -f"
echo ""
echo "Cloudflare Tunnel:"
echo "  - Зайди в Cloudflare Zero Trust → Networks → Tunnels"
echo "  - Создай Tunnel, скопируй token в .env → CLOUDFLARE_TUNNEL_TOKEN"
echo "  - В настройках Tunnel добавь Public Hostname:"
echo "    Subdomain: promo (или другой)"
echo "    Domain: твой домен"
echo "    Service: http://nginx:80"
echo ""
