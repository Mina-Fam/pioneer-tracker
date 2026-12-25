"""Writes build/version.txt, so Windows shows the name and the version of the program. The number comes from tracker.pyw."""
import os, re

HERE = os.path.dirname(os.path.abspath(__file__))
v = re.search(r"^VERSION = '([\d.]+)'", open(os.path.join(HERE, 'tracker.pyw'), encoding='utf-8').read(), re.M).group(1)
four = tuple(([int(n) for n in v.split('.')] + [0] * 4)[:4])
words = {'FileDescription': 'Pioneer Tracker', 'ProductName': 'Pioneer Tracker', 'CompanyName': 'Pioneer Tracker (fan-made)', 'FileVersion': v, 'ProductVersion': v, 'OriginalFilename': 'PioneerTracker.exe', 'LegalCopyright': 'GPL-3.0'}
os.makedirs(os.path.join(HERE, 'build'), exist_ok=True)
with open(os.path.join(HERE, 'build', 'version.txt'), 'w', encoding='utf-8') as f:
    f.write(f"VSVersionInfo(ffi=FixedFileInfo(filevers={four}, prodvers={four}), kids=[StringFileInfo([StringTable('040904B0', {[(k, t) for k, t in words.items()]!r})]), VarFileInfo([VarStruct('Translation', [1033, 1200])])])"
            .replace("[('", "[StringStruct('").replace("), ('", "), StringStruct('"))
print('version', v)
