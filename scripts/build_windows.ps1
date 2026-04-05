$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot\..
py -m venv .venv
.\.venv\Scripts\Activate.ps1
py -m pip install -U pip
py -m pip install -r requirements.txt
py -m PyInstaller -F -w main.py --name CampusSyncDesktop --collect-all PySide6 --collect-all rapidocr_onnxruntime
