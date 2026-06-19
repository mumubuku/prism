import os
import sys
import time

from dulwich.repo import Repo
from dulwich.porcelain import add, commit

project_dir = r"c:\Users\Administrator\Documents\trae_projects\11"
repo_dir = project_dir

print("Initializing git repository...")
try:
    repo = Repo.init(repo_dir)
    print(f"Repository initialized at {repo_dir}")
except Exception as e:
    print(f"Init error: {e}")
    sys.exit(1)

print("Adding files...")
prism_dir = os.path.join(project_dir, "prism")
files_to_add = []

for root, dirs, files in os.walk(prism_dir):
    dirs[:] = [d for d in dirs if d not in {"__pycache__", ".venv312", "node_modules", ".git", "test_projects"}]
    for f in files:
        if f.endswith(".py") or f.endswith(".md") or f.endswith(".toml") or f.endswith(".cfg") or f.endswith(".txt"):
            filepath = os.path.join(root, f)
            relpath = os.path.relpath(filepath, project_dir).replace(os.sep, "/")
            files_to_add.append(relpath)

for root, dirs, files in os.walk(os.path.join(project_dir, "demo_backend")):
    dirs[:] = [d for d in dirs if d not in {"__pycache__", ".venv312", "node_modules", ".git", "target", "build"}]
    for f in files:
        if f.endswith(".java") or f.endswith(".py") or f.endswith(".xml") or f.endswith(".properties") or f.endswith(".yml"):
            filepath = os.path.join(root, f)
            relpath = os.path.relpath(filepath, project_dir).replace(os.sep, "/")
            files_to_add.append(relpath)

print(f"Found {len(files_to_add)} files to add")

for relpath in files_to_add:
    try:
        add(repo, relpath)
        print(f"  Added: {relpath}")
    except Exception as e:
        print(f"  Skip: {relpath} ({e})")

print("Creating initial commit...")
try:
    sha = commit(repo, message="first commit: Prism rule engine + PetClinic test")
    print(f"Commit created: {sha}")
except Exception as e:
    print(f"Commit error: {e}")
    sys.exit(1)

print("Setting up main branch...")
try:
    if "refs/heads/master" in repo.refs:
        repo.refs["refs/heads/main"] = repo.refs["refs/heads/master"]
        print("Created main branch from master")
    else:
        print("main branch already exists or HEAD is main")
except Exception as e:
    print(f"Branch error: {e}")

print("\nDone! Repository initialized and committed.")
print("Next step: push to GitHub (requires authentication)")
