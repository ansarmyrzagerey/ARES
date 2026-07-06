"""
ShadowDomListener: monitors async DOM changes for stability.

Per PROJECT-DETAILS 6.2.D: Inject MutationObserver, keep last "stable snapshot",
track changes before/after key actions. Used when DOM may be changing (e.g.
SPA transitions, lazy-loaded content).
"""
import logging
import time

logger = logging.getLogger(__name__)

OBSERVER_INJECT_SCRIPT = """
(function(win) {
  if (win.__ares_mutation_observer_active) return true;
  win.__ares_dom_change_count = 0;
  win.__ares_dom_last_change = 0;
  var observer = new MutationObserver(function() {
    win.__ares_dom_change_count = (win.__ares_dom_change_count || 0) + 1;
    win.__ares_dom_last_change = Date.now();
  });
  observer.observe(document.documentElement || document.body, {
    childList: true,
    subtree: true,
    attributes: true,
    attributeFilter: ['id', 'class', 'style']
  });
  win.__ares_mutation_observer_active = true;
  return true;
})(window);
"""


class ShadowDomListener:
    """
    Tracks DOM mutations. Call start() before actions, is_stable() to check
    if DOM has settled, get_stable_snapshot() to capture after stability.
    """

    def __init__(self, driver, stability_delay_ms: float = 400):
        self._driver = driver
        self._stability_delay_ms = stability_delay_ms
        self._injected = False

    def start(self) -> None:
        """Inject MutationObserver to track DOM changes."""
        if self._injected:
            return
        try:
            self._driver.execute_script(OBSERVER_INJECT_SCRIPT)
            self._injected = True
        except Exception as e:
            logger.debug("Could not inject MutationObserver: %s", e)

    def is_stable(self) -> bool:
        """
        True if no DOM changes for at least stability_delay_ms.
        Requires start() to have been called.
        """
        if not self._injected:
            return True
        try:
            last = self._driver.execute_script(
                "return window.__ares_dom_last_change || 0;"
            )
            if not last:
                return True
            elapsed = (time.time() * 1000) - last
            return elapsed >= self._stability_delay_ms
        except Exception:
            return True

    def wait_for_stability(
        self,
        timeout_sec: float = 2.0,
        poll_interval_ms: float = 100,
    ) -> bool:
        """
        Wait until DOM is stable or timeout. Returns True if stable.
        """
        self.start()
        deadline = time.time() + timeout_sec
        while time.time() < deadline:
            if self.is_stable():
                return True
            time.sleep(poll_interval_ms / 1000.0)
        return False
