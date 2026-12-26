#!/bin/sh
set -eu
: "${PORT:=8080}"
sed "s/\${PORT}/${PORT}/g" /app/apache.conf > /etc/apache2/sites-enabled/000-default.conf
printf 'Listen %s\n' "${PORT}" > /etc/apache2/ports.conf
exec apache2-foreground
