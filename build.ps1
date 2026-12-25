# Makes dist\PioneerTracker.zip. Needs Python 3.13 with: pip install pyinstaller pillow
param($Python = 'python')
Set-Location $PSScriptRoot
& $Python icon.py
& $Python -m PyInstaller --noconfirm --clean --windowed --name PioneerTracker --icon icon.ico --add-data 'loot.json;.' --add-data 'nodes.json;.' --add-data 'mam.json;.' --add-data 'costs.json;.' --add-data 'drives.json;.' --exclude-module PIL --exclude-module numpy tracker.pyw
if ($LASTEXITCODE) { exit 1 }
Copy-Item README.md, LICENSE dist\PioneerTracker -ErrorAction SilentlyContinue
Compress-Archive dist\PioneerTracker dist\PioneerTracker.zip -Force
