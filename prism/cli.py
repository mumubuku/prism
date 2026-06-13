import click
from pathlib import Path
from prism.models.config import PrismConfig, LLMConfig, TargetConfig, TestStrategyConfig


@click.group()
@click.option("--verbose", "-v", is_flag=True, help="详细输出")
@click.pass_context
def main(ctx, verbose):
    ctx.ensure_object(dict)
    ctx.obj["verbose"] = verbose


@main.command()
@click.argument("project_path", type=click.Path(exists=True))
@click.option("--base-url", "-u", default="http://localhost:8080", help="后端API基础URL")
@click.option("--model", "-m", default="qwen3.6-flash", help="LLM模型名称")
@click.option("--api-key", envvar="DASHSCOPE_API_KEY", help="阿里云API Key")
@click.option("--base-url-llm", default="https://token-plan.cn-beijing.maas.aliyuncs.com/compatible-mode/v1", help="LLM API地址")
@click.option("--output", "-o", default=None, help="报告输出路径")
@click.option("--max-iterations", default=3, help="最大验证迭代次数")
@click.option("--no-boundary", is_flag=True, help="禁用边界值测试")
@click.option("--no-error-path", is_flag=True, help="禁用异常路径测试")
@click.option("--module", "-M", multiple=True, help="只分析指定模块(如 leave,order)")
@click.option("--exclude", "-E", multiple=True, help="排除模块(如 common,util)")
def analyze(project_path, base_url, model, api_key, base_url_llm, output, max_iterations, no_boundary, no_error_path, module, exclude):
    """分析后端项目，通过接口调用发现逻辑问题。"""
    config = PrismConfig(
        llm=LLMConfig(
            model_name=model,
            api_key=api_key or "",
            base_url=base_url_llm,
        ),
        target=TargetConfig(
            project_path=Path(project_path),
            base_url=base_url,
            module_filter=module,
            exclude_modules=exclude or ["common", "util", "config", "core"],
        ),
        strategy=TestStrategyConfig(
            enable_boundary=not no_boundary,
            enable_error_path=not no_error_path,
        ),
        max_iterations=max_iterations,
        verbose=True,
    )

    from prism.pipeline import PrismPipeline
    pipeline = PrismPipeline(config)
    state = pipeline.run()

    if output:
        pipeline.generate_report(state, output)
        click.echo(f"\n报告已保存: {output}")
    else:
        ts = Path(config.output_dir) / f"prism_report_{Path(project_path).name}.md"
        pipeline.generate_report(state, ts)
        click.echo(f"\n报告已保存: {ts}")


@main.command()
@click.argument("project_path", type=click.Path(exists=True))
@click.option("--base-url", "-u", default="http://localhost:8080", help="后端API基础URL")
@click.option("--module", "-M", multiple=True, help="只分析指定模块")
@click.option("--exclude", "-E", multiple=True, help="排除模块")
def scan(project_path, base_url, module, exclude):
    """快速扫描 - 仅分析代码和设计测试用例（不执行）。"""
    config = PrismConfig(
        target=TargetConfig(
            project_path=Path(project_path),
            base_url=base_url,
            module_filter=module,
            exclude_modules=exclude or ["common", "util", "config", "core"],
        ),
        verbose=True,
    )

    from prism.pipeline import PrismPipeline
    pipeline = PrismPipeline(config)
    state = pipeline.scan_only()

    total = sum(len(s.test_cases) for s in state.test_suites)
    click.echo(f"\n共设计 {total} 个测试用例")
    click.echo("使用 `prism analyze` 命令执行测试并发现问题")


@main.command()
@click.argument("project_path", type=click.Path(exists=True))
@click.option("--base-url", "-u", default="http://localhost:8080", help="后端API基础URL")
@click.option("--module", "-M", multiple=True, help="只分析指定模块")
@click.option("--api-key", envvar="DASHSCOPE_API_KEY", help="阿里云API Key")
def chain(project_path, base_url, module, api_key):
    """链路测试 - 分析代码、构建业务链路、执行链路测试。"""
    config = PrismConfig(
        llm=LLMConfig(api_key=api_key or ""),
        target=TargetConfig(
            project_path=Path(project_path),
            base_url=base_url,
            module_filter=module,
        ),
        verbose=True,
    )

    from prism.pipeline import PrismPipeline
    pipeline = PrismPipeline(config)
    state = pipeline.chain_only()

    from prism.utils.chain_doc import generate_chain_doc_to_file
    doc_path = Path(config.output_dir) / "chain_doc.md"
    generate_chain_doc_to_file(state, str(doc_path))
    click.echo(f"\n链路文档已保存: {doc_path}")


@main.command()
def version():
    """显示版本信息。"""
    from prism import __version__
    click.echo(f"Prism v{__version__}")


if __name__ == "__main__":
    main()
