#!/bin/bash
cd "$(dirname "$0")"
bash build_mac.sh
echo
read -n 1 -s -r -p "Pressione qualquer tecla para fechar..."
