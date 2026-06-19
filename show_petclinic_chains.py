import json
from pathlib import Path
from prism.models.config import PrismConfig, TargetConfig
from prism.tools.code_reader import JavaCodeReader
from prism.tools.chain_builder import ChainBuilder

print("=" * 70)
print("项目2: Spring PetClinic REST (宠物诊所)")
print("=" * 70)

config2 = PrismConfig()
config2.target = TargetConfig(
    project_path=Path(r"test_projects\spring-petclinic-rest-master"),
    source_dirs=["src/main/java"],
    base_url="http://localhost:9966/petclinic",
)

reader = JavaCodeReader()
analysis2 = reader.read_project(config2.target.project_path, config2.target.source_dirs)

print(f"\n识别到的端点 ({len(analysis2.endpoints)} 个):")
for ep in analysis2.endpoints:
    print(f"  [{ep.method.value}] {ep.path} — {ep.name}")

print(f"\n安全信息:")
si = analysis2.security_info
print(f"  认证类型: {si.auth_type}")
print(f"  需要的角色: {si.roles_required}")
print(f"  安全配置类: {si.security_config_class}")

builder2 = ChainBuilder(config2)
chains2 = builder2.build_chains(analysis2, "http://localhost:9966/petclinic")

print(f"\n构建的链路 ({len(chains2)} 条):")
for chain in chains2:
    print(f"\n  链路: {chain.name}")
    print(f"  ID: {chain.id}")
    print(f"  描述: {chain.description}")
    print(f"  业务流程: {chain.business_flow}")
    print(f"  步骤:")
    for step in chain.steps:
        body_str = json.dumps(step.body, ensure_ascii=False) if step.body else "无"
        print(f"    Step {step.step_order}: {step.name}")
        print(f"      方法: {step.method.value}  URL: {step.url}")
        print(f"      请求体: {body_str}")
        print(f"      预期状态码: {step.expected_status}")
