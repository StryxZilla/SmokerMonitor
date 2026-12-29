"""Build using the active runtime and include its TLS policy if present."""
from pathlib import Path
import ssl
import PyInstaller.__main__

options = ['--noconfirm', '--clean', '--onefile', '--windowed', '--name', 'PitLog', '--icon', 'PitLog.ico', '--distpath', '.', '--add-data', '192.png;.', '--add-data', '512.png;.', '--add-data', 'app.webmanifest;.', '--add-data', 'sw.js;.', '--add-data', 'index.html;.', '--add-data', 'app.js;.', '--add-data', 'style.css;.']
options.extend(["--collect-all","pillow_heif"])
policy = Path(ssl.__file__).with_name("codex-rejected-cas.pem")
if policy.is_file():
    options.extend(["--add-data", str(policy) + ";."])
PyInstaller.__main__.run(options + ["home.py"])
