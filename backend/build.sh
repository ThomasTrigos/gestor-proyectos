#!/usr/bin/env bash
# Exit on error
set -o errexit

echo "==> Instalando dependencias de Python..."
pip install --upgrade pip
pip install -r requirements.txt

echo "==> Recolectando archivos estáticos..."
python manage.py collectstatic --no-input

echo "==> Aplicando migraciones de base de datos..."
python manage.py migrate

echo "==> Asegurando tabla de cache persistente..."
python manage.py createcachetable django_cache_table || true

echo "==> Verificando usuarios iniciales base (no destructivo)..."
python manage.py ensure_initial_users

if [ "$RUN_SEED_DATA" = "force" ]; then
    echo "==> Poblando datos iniciales de prueba (modo forzado explícito)..."
    python manage.py seed_data --confirmar-produccion
fi

echo "==> Build finalizado exitosamente."
