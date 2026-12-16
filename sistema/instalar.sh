#!/bin/bash
# Diamante+ - instala y activa los servicios del sistema (requiere sudo)
set -e
cd "$(dirname "$0")"
sudo -u admin mkdir -p /home/admin/diamante/entrada/historial /home/admin/diamante/trabajo /home/admin/diamante/clips /home/admin/diamante/logs
sudo cp diamante-entrada.path diamante-entrada.service diamante-cola.service diamante-cola.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now diamante-entrada.path diamante-cola.timer
systemctl --no-pager status diamante-entrada.path diamante-cola.timer | grep -E "Loaded|Active"
