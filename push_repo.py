import os
import sys

from dulwich.repo import Repo
from dulwich.porcelain import push

project_dir = r"c:\Users\Administrator\Documents\trae_projects\11"
repo = Repo(project_dir)

print("Current refs:")
refs_dict = repo.refs.as_dict()
for ref, sha in refs_dict.items():
    if isinstance(ref, bytes):
        ref = ref.decode()
    if isinstance(sha, bytes):
        sha = sha.decode()
    print(f"  {ref}: {sha}")

print("\nSetting up main branch...")
master_sha = refs_dict.get(b"refs/heads/master")
if master_sha:
    repo.refs[b"refs/heads/main"] = master_sha
    print(f"Created refs/heads/main from master: {master_sha}")
else:
    print("No master branch found")

print("\nAdding remote origin...")
config = repo.get_config()
config.set((b"remote", b"origin"), b"url", b"https://github.com/mumubuku/prism.git")
print("Remote origin set to https://github.com/mumubuku/prism.git")

print("\nAttempting push...")
try:
    push(repo, "https://github.com/mumubuku/prism.git", b"refs/heads/main")
    print("Push successful!")
except Exception as e:
    print(f"Push failed: {e}")
    print("\nPush requires GitHub authentication.")
    print("You need to provide a GitHub Personal Access Token (PAT).")
