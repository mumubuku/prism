import urllib.request
import zipfile
import os
import shutil
import sys

portable_url = "https://github.com/git-for-windows/git/releases/download/v2.47.1.windows.1/PortableGit-2.47.1-64-bit.7z.exe"
download_path = r"c:\Users\Administrator\Documents\trae_projects\11\PortableGit.7z.exe"

print("Trying alternative: checking if Git is already in common paths...")
common_paths = [
    r"C:\Program Files\Git\cmd\git.exe",
    r"C:\Program Files (x86)\Git\cmd\git.exe",
    r"C:\Git\cmd\git.exe",
]
for p in common_paths:
    if os.path.exists(p):
        print(f"Found Git at: {p}")
        sys.exit(0)

print("Git not found in common paths.")
print("Checking if installer already downloaded...")

installer_path = os.path.join(os.environ.get("TEMP", r"C:\Temp"), "GitInstaller.exe")
if os.path.exists(installer_path) and os.path.getsize(installer_path) > 50000000:
    print(f"Installer already downloaded: {installer_path} ({os.path.getsize(installer_path)} bytes)")
else:
    print("Installer not found or too small. Need to download Git manually.")
    print("Please install Git from: https://git-scm.com/download/win")
