#!/bin/bash
# SevenKeep — gera o app e o instalador (.dmg) para Mac.
# No Terminal, dentro desta pasta:  bash build_mac.sh
set -e
cd "$(dirname "$0")"
VERSAO="1.4.0"
YTDLP_VERSAO="2026.11.23"   # versão fixa: o inventário de licenças precisa saber exatamente o que vai no instalador

echo "== SevenKeep para Mac =="

echo "[1/6] Python"
if ! command -v python3 >/dev/null; then
  echo "Instale o Python 3.12 em https://www.python.org/downloads/ e rode de novo."
  exit 1
fi
python3 --version

echo "[2/6] Ambiente virtual e bibliotecas"
[ -d .venv ] || python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip >/dev/null
python -m pip install -r requirements.txt

ARCH="$(uname -m)"   # arm64 = Apple Silicon (M1, M2...), x86_64 = Intel
if [ "$ARCH" = "arm64" ]; then FF_ARCH="arm64"; else FF_ARCH="amd64"; fi
echo "Processador: $ARCH"

mkdir -p bin
echo "[3/6] Motor de download (yt-dlp $YTDLP_VERSAO)"
curl -L --fail -o bin/yt-dlp_macos "https://github.com/yt-dlp/yt-dlp/releases/download/$YTDLP_VERSAO/yt-dlp_macos"
chmod +x bin/yt-dlp_macos

echo "[4/6] ffmpeg ($FF_ARCH)"
if [ ! -f bin/ffmpeg ] || [ "$(cat bin/.arch 2>/dev/null)" != "$FF_ARCH" ]; then
  rm -f bin/ffmpeg bin/ffprobe
  curl -L --fail -o /tmp/sk-ffmpeg.zip  "https://ffmpeg.martin-riedl.de/redirect/latest/macos/$FF_ARCH/release/ffmpeg.zip"
  curl -L --fail -o /tmp/sk-ffprobe.zip "https://ffmpeg.martin-riedl.de/redirect/latest/macos/$FF_ARCH/release/ffprobe.zip"
  unzip -o -q /tmp/sk-ffmpeg.zip -d bin
  unzip -o -q /tmp/sk-ffprobe.zip -d bin
  rm -f /tmp/sk-ffmpeg.zip /tmp/sk-ffprobe.zip
  chmod +x bin/ffmpeg bin/ffprobe
  echo "$FF_ARCH" > bin/.arch
fi
xattr -dr com.apple.quarantine bin 2>/dev/null || true
rm -f bin/*.exe

echo "[5/6] Inventário de licenças e geração do app"
python gerar_inventario.py >/dev/null
pyinstaller --noconfirm --clean --windowed --name "SevenKeep" \
  --icon assets/icone.png \
  --osx-bundle-identifier "br.com.sevenkeep.app" \
  --add-data "web:web" --add-data "bin:bin" --add-data "legal:legal" \
  --distpath dist_mac --workpath build_mac \
  app.py

echo "[6/6] Gerando o instalador (.dmg)"
mkdir -p instalador
STAGE="$(mktemp -d)"
cp -R "dist_mac/SevenKeep.app" "$STAGE/"
ln -s /Applications "$STAGE/Aplicativos"
mkdir -p "$STAGE/Documentos legais"
cp legal/LICENSE.txt legal/THIRD_PARTY_LICENSES.txt legal/TERMS_OF_USE.txt legal/PRIVACY_POLICY.txt "$STAGE/Documentos legais/"
DMG="instalador/SevenKeep-$VERSAO-Mac-$ARCH.dmg"
rm -f "$DMG"
hdiutil create -volname "SevenKeep" -srcfolder "$STAGE" -ov -format UDZO "$DMG" >/dev/null
rm -rf "$STAGE"

echo
echo "Pronto!"
echo "  App:        $(pwd)/dist_mac/SevenKeep.app"
echo "  Instalador: $(pwd)/$DMG"
echo
echo "Para instalar: abra o .dmg e arraste o SevenKeep para Aplicativos."
echo "Na primeira vez o Mac bloqueia (app sem assinatura da Apple):"
echo "Ajustes do Sistema › Privacidade e Segurança › 'Abrir mesmo assim'."
open instalador
