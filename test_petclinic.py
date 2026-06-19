import sys
sys.path.insert(0, r"c:\Users\Administrator\Documents\trae_projects\11")

from pathlib import Path
from prism.models.config import PrismConfig, TargetConfig
from prism.tools.code_reader import JavaCodeReader
from prism.tools.chain_builder import ChainBuilder

config = PrismConfig()
config.target = TargetConfig(
    project_path=Path(r"c:\Users\Administrator\Documents\trae_projects\11\test_projects\spring-petclinic-rest-master"),
    source_dirs=["src/main/java"],
    base_url="http://localhost:9966",
)

reader = JavaCodeReader()
analysis = reader.read_project(
    config.target.project_path,
    config.target.source_dirs,
)

print("=" * 60)
print("Prism 代码分析结果 - Spring PetClinic REST")
print("=" * 60)
print(f"端点数: {len(analysis.endpoints)}")
print(f"调用链数: {len(analysis.call_chains)}")
print(f"模块数: {len(analysis.modules)}")
print(f"DTO registry: {len(analysis.dto_registry)} 个")
print(f"Enum registry: {len(analysis.enum_registry)} 个")

for mod_name, mod_info in analysis.modules.items():
    print(f"\n  模块: {mod_name}")
    print(f"    Controllers: {len(mod_info.controllers)}")
    print(f"    Services: {len(mod_info.services)}")
    print(f"    Endpoints: {len(mod_info.endpoints)}")

print("\n--- 端点列表 ---")
for ep in analysis.endpoints:
    print(f"  [{ep.method.value}] {ep.path} - {ep.name}")
    if ep.parameters:
        for p in ep.parameters:
            print(f"    参数: {p.name} ({p.param_type}, {p.location}, required={p.required})")
    if ep.business_rules:
        for r in ep.business_rules[:3]:
            print(f"    规则: {r}")
    print(f"    controller: {ep.controller_class}")

print("\n--- DTO Registry ---")
for name, fields in analysis.dto_registry.items():
    print(f"  {name}: {list(fields.keys())[:5]}...")

print("\n--- Enum Registry ---")
for name, values in analysis.enum_registry.items():
    print(f"  {name}: {values[:5]}")

print("\n--- Security Info ---")
si = analysis.security_info
print(f"  Auth type: {si.auth_type}")
print(f"  Auth annotations: {si.auth_annotations[:5]}")
print(f"  Roles required: {si.roles_required}")
print(f"  Security config class: {si.security_config_class}")

builder = ChainBuilder()
chains = builder.build_chains(analysis, "http://localhost:9966")
print(f"\n--- 链路构建 ---")
print(f"链路数: {len(chains)}")
for chain in chains:
    print(f"\n  {chain.name}")
    print(f"    描述: {chain.description}")
    print(f"    流程: {chain.business_flow}")
    for step in chain.steps:
        print(f"      Step {step.step_order}: {step.name} [{step.method.value}] {step.url}")
        if step.body:
            print(f"        body: {step.body}")
        if step.expected_status != 200:
            print(f"        expected_status: {step.expected_status}")
