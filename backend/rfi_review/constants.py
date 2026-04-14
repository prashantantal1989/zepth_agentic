AGENT_VERSION = "1.3.0"
AI_DRAWING_CAP = 8
AI_CONTEXT_TOKEN_CAP = 32000
DRAFT_MODEL = "gpt-4o-2024-11-20"
PLANNER_MODEL = "gpt-4o-mini"
VISION_MODEL = "gpt-4o-mini"

CONF_HIGH = 0.80
CONF_MED = 0.55


def confidence_label(score: float) -> str:
    if score >= CONF_HIGH:
        return "High"
    if score >= CONF_MED:
        return "Medium"
    return "Low"
