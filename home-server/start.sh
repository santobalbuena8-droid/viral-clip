#!/usr/bin/env bash
# RD Viral Studio en tu PC (Mac/Linux). Accesible desde el celular en la misma Wi-Fi.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
PORT="${PORT:-8741}"
export MAX_DURATION_SEC="${MAX_DURATION_SEC:-0}"

PY=""
for c in python3.12 python3.11 python3.10 python3 python; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info>=(3,10) else 1)'; then PY="$c"; break; fi
done
if [[ -z "$PY" ]]; then
  echo "Falta Python 3.10+. Mac: brew install python   Linux: sudo apt install python3 python3-venv"; exit 1
fi
if ! command -v ffmpeg >/dev/null 2>&1; then
  echo "Falta FFmpeg. Mac: brew install ffmpeg   Linux: sudo apt install ffmpeg"; exit 1
fi
[[ -x .venv/bin/python ]] || { echo "Creando entorno (solo la primera vez)..."; "$PY" -m venv .venv; }
echo "Instalando / actualizando librerías (yt-dlp al día)..."
.venv/bin/python -m pip install -q --disable-pip-version-check -r requirements.txt
.venv/bin/python -m pip install -q --disable-pip-version-check --upgrade yt-dlp

CFG="$ROOT/home-server/config.txt"
if [[ ! -f "$CFG" ]]; then
  printf 'PIN=%06d\nPROJECT_DAYS=30\n' "$(( (RANDOM * 32768 + RANDOM) % 900000 + 100000 ))" > "$CFG"
fi
PIN="$(grep -m1 '^PIN=' "$CFG" | cut -d= -f2 | tr -d '\r ')"

# Túnel gratis de Cloudflare (link para cualquier celular)
mkdir -p "$ROOT/tools"
CF="$ROOT/tools/cloudflared"
if ! command -v cloudflared >/dev/null 2>&1 && [[ ! -x "$CF" ]]; then
  case "$(uname -s)-$(uname -m)" in
    Linux-x86_64) CFURL=https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64 ;;
    Linux-aarch64) CFURL=https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-arm64 ;;
    *) CFURL="" ;;
  esac
  if [[ -n "$CFURL" ]]; then curl -fsSL -o "$CF" "$CFURL" && chmod +x "$CF" || rm -f "$CF"
  elif command -v brew >/dev/null 2>&1; then brew install cloudflared || true; fi
fi
command -v cloudflared >/dev/null 2>&1 && CF="$(command -v cloudflared)"
PUBLIC=""
if [[ -x "$CF" ]]; then
  : > "$ROOT/tools/cloudflared.log"; rm -f "$ROOT/tools/public-url.txt"
  "$CF" tunnel --no-autoupdate --protocol http2 --url "http://localhost:${PORT}" > "$ROOT/tools/cloudflared.log" 2>&1 &
  CFPID=$!
  trap 'kill $CFPID 2>/dev/null || true' EXIT
  for _ in $(seq 1 30); do
    PUBLIC="$(grep -o 'https://[a-z0-9-]*\.trycloudflare\.com' "$ROOT/tools/cloudflared.log" | tail -1 || true)"
    [[ -n "$PUBLIC" ]] && break; sleep 1
  done
  [[ -n "$PUBLIC" ]] && echo "$PUBLIC" > "$ROOT/tools/public-url.txt"
fi

IP=""
if command -v ipconfig >/dev/null 2>&1; then IP="$(ipconfig getifaddr en0 2>/dev/null || true)"; fi
[[ -n "$IP" ]] || IP="$(hostname -I 2>/dev/null | awk '{print $1}' || true)"
[[ -n "$IP" ]] || IP="TU_IP"
echo
echo "##########################################################"
echo "#   RD VIRAL STUDIO ESTÁ ENCENDIDO"
echo "#   En tu celular abre Chrome y escribe:"
echo "#      http://${IP}:${PORT}/web.html"
echo "#   (celular y PC en la MISMA Wi-Fi)"
echo "#"
echo "#   LINK PARA CUALQUIER CELULAR:"
echo "#      ${PUBLIC:-(no disponible)}"
echo "#"
echo "#   PIN: ${PIN}"
echo "##########################################################"
echo "Para apagar: Ctrl+C"
( sleep 3; (command -v xdg-open >/dev/null && xdg-open "http://localhost:${PORT}/web.html" || command -v open >/dev/null && open "http://localhost:${PORT}/web.html") >/dev/null 2>&1 || true ) &
.venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port "$PORT"
