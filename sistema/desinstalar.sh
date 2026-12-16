#!/bin/bash
# Diamante+ - detiene y quita los servicios (no borra datos ni videos)
sudo systemctl disable --now diamante-entrada.path diamante-cola.timer 2>/dev/null
sudo rm -f /etc/systemd/system/diamante-entrada.path /etc/systemd/system/diamante-entrada.service \
           /etc/systemd/system/diamante-cola.service /etc/systemd/system/diamante-cola.timer
sudo systemctl daemon-reload
echo "Servicios de Diamante+ quitados"
