"""
DomSnapshotter: captures page source for LLM selector repair.

Per PROJECT-DETAILS 6.2.B: captures page source, optional visible text,
screenshot, overlay detection. MVP captures page source with truncation
to fit LLM context limits.
"""
import hashlib


class DomSnapshotter:
    """Captures DOM snapshot from a WebDriver."""

    DEFAULT_MAX_CHARS = 25_000

    def __init__(self, max_chars: int | None = None):
        self.max_chars = max_chars or self.DEFAULT_MAX_CHARS

    def capture(self, driver) -> tuple[str, str]:
        """
        Capture page source from driver.

        Returns:
            (snippet, dom_hash): truncated HTML and SHA256 hash of full source
            for the registry (NFR-2).
        """
        full_source = driver.page_source or ""
        dom_hash = hashlib.sha256(full_source.encode("utf-8", errors="replace")).hexdigest()[:16]

        if len(full_source) <= self.max_chars:
            snippet = full_source
        else:
            # Prefer keeping structure: take from start (usually has body/main)
            snippet = full_source[: self.max_chars] + "\n<!-- ... truncated ... -->"

        return snippet, dom_hash
