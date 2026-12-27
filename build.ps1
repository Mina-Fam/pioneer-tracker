# Makes dist\PioneerTracker.zip. Needs Python 3.13 with: pip install pyinstaller pillow
param($Python = 'python')
Set-Location $PSScriptRoot
& $Python icon.py
& $Python version.py
if ($LASTEXITCODE) { exit 1 }
& $Python -m PyInstaller --noconfirm --clean --windowed --name PioneerTracker --icon icon.ico --version-file build\version.txt --add-data 'lang;lang' --add-data 'loot.json;.' --add-data 'nodes.json;.' --add-data 'mam.json;.' --add-data 'water.json;.' --add-data 'costs.json;.' --add-data 'drives.json;.' --add-data 'biomes.txt;.' --exclude-module PIL --exclude-module numpy tracker.pyw
if ($LASTEXITCODE) { exit 1 }
Copy-Item README.md, LICENSE, CHANGELOG.md dist\PioneerTracker -ErrorAction SilentlyContinue
Compress-Archive dist\PioneerTracker dist\PioneerTracker.zip -Force
