#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
python3 -m venv .venv
source .venv/bin/activate
pip install -U pip
pip install -r requirements.txt
pyinstaller -F -w main.py --name CampusSyncDesktop --collect-all PySide6 --collect-all rapidocr_onnxruntime
