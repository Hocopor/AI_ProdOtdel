"""
Registry агентов — создаёт нужный агент по его типу.
Добавляй новых агентов сюда по мере разработки.
"""
from app.agents.base import BaseAgent, AgentType
from app.core.llm_router import LLMProvider


def get_agent(agent_type: str, project_id: int, project_name: str, provider: LLMProvider) -> BaseAgent:
    from app.agents.cmo import CMOAgent
    from app.agents.visual_producer import VisualProducerAgent
    from app.agents.market_analyst import MarketAnalystAgent
    from app.agents.strategist import StrategistAgent
    from app.agents.content_planner import ContentPlannerAgent
    from app.agents.copywriter import CopywriterAgent
    from app.agents.seo import SEOAgent
    from app.agents.publisher import PublisherAgent
    from app.agents.community import CommunityAgent
    from app.agents.kpi_analyst import KPIAnalystAgent
    from app.agents.support import SupportAgent

    registry = {
        AgentType.CMO: CMOAgent,
        AgentType.MARKET_ANALYST: MarketAnalystAgent,
        AgentType.STRATEGIST: StrategistAgent,
        AgentType.CONTENT_PLANNER: ContentPlannerAgent,
        AgentType.COPYWRITER: CopywriterAgent,
        AgentType.VISUAL_PRODUCER: VisualProducerAgent,
        AgentType.SEO: SEOAgent,
        AgentType.PUBLISHER: PublisherAgent,
        AgentType.COMMUNITY: CommunityAgent,
        AgentType.KPI_ANALYST: KPIAnalystAgent,
        AgentType.SUPPORT: SupportAgent,
    }

    cls = registry.get(AgentType(agent_type))
    if not cls:
        raise ValueError(f"Unknown agent type: {agent_type}")

    return cls(project_id=project_id, project_name=project_name, llm_provider=provider)
