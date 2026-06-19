import urllib.request
import zipfile
import os

url = "https://github.com/spring-petclinic/spring-petclinic-rest/archive/refs/heads/master.zip"
dest_dir = r"c:\Users\Administrator\Documents\trae_projects\11\test_projects"
dest = os.path.join(dest_dir, "petclinic.zip")

os.makedirs(dest_dir, exist_ok=True)

print("Downloading spring-petclinic-rest...")
urllib.request.urlretrieve(url, dest)
print(f"Downloaded {os.path.getsize(dest)} bytes")

print("Extracting...")
with zipfile.ZipFile(dest, "r") as z:
    z.extractall(dest_dir)
    print(f"Extracted {len(z.namelist())} files")

os.remove(dest)
print("Done!")

extracted_dir = os.path.join(dest_dir, "spring-petclinic-rest-master")
print(f"Project at: {extracted_dir}")

src_dir = os.path.join(extracted_dir, "src", "main", "java")
if os.path.exists(src_dir):
    java_files = []
    for root, dirs, files in os.walk(src_dir):
        for f in files:
            if f.endswith(".java"):
                java_files.append(os.path.join(root, f))
    print(f"Java files: {len(java_files)}")
    for jf in java_files[:20]:
        print(f"  {jf}")
