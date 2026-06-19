import sys
sys.path.insert(0, r"c:\Users\Administrator\Documents\trae_projects\11")

from pathlib import Path
from prism.models.config import PrismConfig, TargetConfig
from prism.tools.code_reader import JavaCodeReader
from prism.tools.chain_builder import ChainBuilder

config = PrismConfig()
config.target = TargetConfig(
    project_path=Path(r"c:\Users\Administrator\Documents\trae_projects\11\demo_backend\leave_java_src"),
    source_dirs=["."],
    base_url="http://localhost:18081",
)

reader = JavaCodeReader()
analysis = reader.read_project(config.target.project_path, config.target.source_dirs)

print(f"Endpoints: {len(analysis.endpoints)}")
for ep in analysis.endpoints:
    print(f"  [{ep.method.value}] {ep.path} - {ep.name}")

builder = ChainBuilder()
chains = builder.build_chains(analysis, "http://localhost:18081")
print(f"Chains: {len(chains)}")
for c in chains:
    print(f"  {c.name}: {c.business_flow}")
