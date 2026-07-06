"""
HealingWebDriver: wraps WebDriver, intercepts find_element with try/catch.

On NoSuchElementException: capture DOM, heuristic candidates, LLM repair,
fallback to heuristic selector, log. Per PROJECT-DETAILS 6.1, 6.3.
"""
import logging
from typing import Any

from selenium.common.exceptions import NoSuchElementException

from .dom_snapshotter import DomSnapshotter
from .heuristic_matcher import HeuristicMatcher
from .llm_repair import LLMSelectorRepairClient
from .registry import HealingRegistry
from .shadow_dom_listener import ShadowDomListener

logger = logging.getLogger(__name__)


def _selector_to_str(by: str, value: str) -> str:
    """String representation for logging."""
    by_lower = (by or "").lower().replace("by.", "")
    if by_lower == "id":
        return f"#{value}"
    if by_lower == "css selector":
        return value
    if by_lower == "xpath":
        return value
    return f"{by}={value}"


class HealingWebDriver:
    """
    Wraps a Selenium WebDriver. Intercepts find_element/find_elements.
    On failure: snapshot DOM, call LLM repair, retry with new selector, log.
    """

    def __init__(
        self,
        driver,
        *,
        snapshotter: DomSnapshotter | None = None,
        heuristic_matcher: HeuristicMatcher | None = None,
        llm_repair: LLMSelectorRepairClient | None = None,
        registry: HealingRegistry | None = None,
        shadow_listener: ShadowDomListener | None = None,
        enabled: bool = True,
    ):
        self._driver = driver
        self._snapshotter = snapshotter or DomSnapshotter()
        self._heuristic = heuristic_matcher or HeuristicMatcher(top_n=5)
        self._llm_repair = llm_repair or LLMSelectorRepairClient()
        self._registry = registry or HealingRegistry()
        self._shadow_listener = shadow_listener or ShadowDomListener(driver)
        self._enabled = enabled and self._llm_repair.is_available
        self._current_test: str = ""

    def __getattr__(self, name: str) -> Any:
        """Delegate all other attributes to the underlying driver."""
        return getattr(self._driver, name)

    @property
    def current_test(self) -> str:
        return self._current_test or "unknown"

    @current_test.setter
    def current_test(self, value: str) -> None:
        self._current_test = value or ""

    def find_element(self, by: str, value: str, *, action_intent: str = ""):
        """
        Find element. On NoSuchElementException, attempt healing if enabled.
        """
        try:
            return self._driver.find_element(by, value)
        except NoSuchElementException as e:
            if not self._enabled:
                raise

            # Optionally wait for DOM stability before capture
            self._shadow_listener.start()
            self._shadow_listener.wait_for_stability(timeout_sec=0.5)

            dom_snippet, dom_hash = self._snapshotter.capture(self._driver)
            intent = action_intent or f"find by {by}={value}"
            old_sel_str = _selector_to_str(by, value)

            # Heuristic scoring + metadata for LLM/fallback
            snippets, selectors = self._heuristic.find_candidates(
                dom_snippet, old_sel_str, intent
            )

            repaired = self._llm_repair.repair(
                self._driver,
                old_by=by,
                old_value=value,
                dom_snippet=dom_snippet,
                action_intent=intent,
                dom_hash=dom_hash,
                heuristic_snippets=snippets if snippets else None,
                heuristic_selectors=selectors if selectors else None,
            )
            if not repaired:
                logger.warning(
                    "Healing failed for %s; re-raising original NoSuchElementException",
                    _selector_to_str(by, value),
                )
                raise

            new_by, new_selector = repaired
            el = self._driver.find_element(new_by, new_selector)

            self._registry.log(
                test_case_id=self.current_test,
                page_url=self._driver.current_url,
                old_selector=_selector_to_str(by, value),
                new_selector=new_selector if new_by == "css selector" else f"xpath:{new_selector}",
                dom_hash=dom_hash,
                confidence=1.0,
            )
            logger.info(
                "Healed selector: %s -> %s (test=%s)",
                _selector_to_str(by, value),
                new_selector,
                self.current_test,
            )
            return el

    def find_elements(self, by: str, value: str, *, action_intent: str = ""):
        """
        Find elements.

        IMPORTANT: do NOT auto-heal on empty results.
        `find_elements()` is frequently used for absence checks (e.g. asserting an
        overlay is gone). Auto-healing here would change Selenium semantics and
        can create false positives by returning unrelated elements.
        """
        return self._driver.find_elements(by, value)
