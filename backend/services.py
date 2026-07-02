"""Service singletons — initialized once, imported by all routers."""
from rag_service import RAGService
from agent_service import LangChainAgentService
from quality_service import QualityService
from quality_loop_service import QualityLoopService
from diagram_service import DiagramService
from insights_service import InsightsService
from export_service import ExportService
from tech_stack_service import TechStackService
from agent_studio_service import AgentStudioService
from agent_kb_service import AgentKnowledgeBase
from agent_execution_service import AgentExecutionService

rag_service = RAGService()
agent_service = LangChainAgentService()
quality_service = QualityService()
quality_loop_service = QualityLoopService(agent_service, rag_service)
diagram_service = DiagramService()
insights_service = InsightsService()
export_service = ExportService()
tech_stack_service = TechStackService()
agent_studio_service = AgentStudioService()
# Custom AI Agents module — per-agent vector KB + unified execution engine
agent_kb_service = AgentKnowledgeBase()
agent_execution_service = AgentExecutionService(kb_service=agent_kb_service)
