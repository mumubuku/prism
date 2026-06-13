from prism.models.config import PrismConfig

__version__ = "0.2.0"


def create_prism(config: PrismConfig | None = None):
    from prism.agents.orchestrator import PrismOrchestrator
    cfg = config or PrismConfig()
    return PrismOrchestrator(cfg)
