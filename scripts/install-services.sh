#!/bin/sh
set -eu
repo_root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
unit_root="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
application_root="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
start_services=true
install_tray=true
for option in "$@"; do
  case "$option" in
    --no-start) start_services=false;;
    --no-tray) install_tray=false;;
    *) echo "usage: $0 [--no-start] [--no-tray]" >&2; exit 2;;
  esac
done
for tool in npm systemctl; do command -v "$tool" >/dev/null || { echo "$tool is required" >&2; exit 1; }; done
python=$("${PYTHON:-python3}" -c 'import sys; print(sys.executable)')
tray_python=$python
if $install_tray; then
  tray_python=$("${TRAY_PYTHON:-$python}" -c 'import sys; print(sys.executable)')
  PYSTRAY_BACKEND=appindicator "$tray_python" -c "from the_harness.tray_process import expose_system_gi; expose_system_gi(); import pystray" || {
    echo "Tray needs Harness, pystray and GI/AppIndicator bindings in TRAY_PYTHON (defaults to PYTHON). Use --no-tray to omit it." >&2; exit 1;
  }
fi
case "$repo_root" in *[[:space:]]*) echo "Checkout path must not contain spaces" >&2; exit 1;; esac
cd "$repo_root"
"$python" -c "import the_harness, playwright"
npm ci
PLAYWRIGHT_BROWSERS_PATH="$repo_root/.playwright-browsers" "$python" -m playwright install chromium
npm run build
"$python" -m the_harness.control data-root --machine-root "$HOME/.the_harness_assistant" >/dev/null
mkdir -p "$unit_root" "$application_root"
escaped_root=$(printf '%s' "$repo_root" | sed 's/[&|]/\\&/g')
escaped_python=$(printf '%s' "$python" | sed 's/[&|]/\\&/g')
escaped_tray_python=$(printf '%s' "$tray_python" | sed 's/[&|]/\\&/g')
escaped_npm=$(command -v npm | sed 's/[&|]/\\&/g')
escaped_node_dir=$(dirname "$(command -v node)" | sed 's/[&|]/\\&/g')
for template in "$repo_root"/packaging/systemd/*.service.in; do
  target="$unit_root/$(basename "${template%.in}")"
  unit_python=$escaped_python
  if [ "$(basename "$template")" = "the-harness-tray.service.in" ]; then
    $install_tray || continue
    unit_python=$escaped_tray_python
  fi
  sed -e "s|@REPO_ROOT@|$escaped_root|g" -e "s|@PYTHON@|$unit_python|g" -e "s|@NPM@|$escaped_npm|g" -e "s|@NODE_DIR@|$escaped_node_dir|g" "$template" > "$target"
done
sed -e "s|@REPO_ROOT@|$escaped_root|g" -e "s|@PYTHON@|$escaped_python|g" packaging/the-harness.desktop.in > "$application_root/the-harness.desktop"
systemctl --user daemon-reload
systemctl --user enable the-harness.service the-harness-ui.service
systemctl --user reenable the-harness-browser.service
if $install_tray; then systemctl --user enable the-harness-tray.service; fi
if $start_services; then
  systemctl --user restart the-harness-ui.service the-harness-browser.service the-harness.service
  if $install_tray; then systemctl --user restart the-harness-tray.service; fi
fi
echo "The Harness installed from $repo_root (loopback only)"
