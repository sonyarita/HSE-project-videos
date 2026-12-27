#!/bin/sh
set -eu
cd "$(dirname "$0")"

if [ ! -e .env ]; then
    umask 077
    db_password=$(openssl rand -hex 32)
    jwt_secret=$(openssl rand -hex 32)
    admin_password=$(openssl rand -hex 32)
    cat > .env <<EOF
POSTGRES_PASSWORD=$db_password
JWT_SECRET=$jwt_secret
ADMIN_PASSWORD=$admin_password
API_PORT=8127
EOF
fi

docker compose up --build -d --wait
docker compose port api 8000
