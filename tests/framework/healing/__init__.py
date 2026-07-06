"""
Self-healing Selenium framework.

On element lookup failure: capture DOM, heuristic candidates, LLM repair,
fallback to heuristic selector, log. Includes ShadowDomListener for stability.
"""
from .driver import HealingWebDriver
from .dom_snapshotter import DomSnapshotter
from .heuristic_matcher import HeuristicMatcher
from .llm_repair import LLMSelectorRepairClient
from .registry import HealingRegistry
from .shadow_dom_listener import ShadowDomListener

__all__ = [
    "HealingWebDriver",
    "DomSnapshotter",
    "HeuristicMatcher",
    "LLMSelectorRepairClient",
    "HealingRegistry",
    "ShadowDomListener",
]
