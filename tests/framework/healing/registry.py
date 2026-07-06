"""
HealingRegistry: persistent log of heal events for developer follow-up.

Per NFR-2, each heal log entry must include:
- old selector
- new selector
- page URL
- timestamp
- DOM snippet hash / reference id
- test case name
"""
import json
import os
from datetime import datetime, timezone
from pathlib import Path

# Default: tests/artifacts/heal_log.jsonl (one JSON object per line)
DEFAULT_LOG_PATH = (
    Path(__file__).resolve().parent.parent.parent / "artifacts" / "heal_log.jsonl"
)


class HealingRegistry:
    """Appends heal events to a JSONL file."""

    def __init__(self, log_path: str | Path | None = None):
        path = log_path or os.environ.get("ARES_HEAL_LOG_PATH") or DEFAULT_LOG_PATH
        self.log_path = Path(path)
        self.log_path.parent.mkdir(parents=True, exist_ok=True)

    def log(
        self,
        *,
        test_case_id: str,
        page_url: str,
        old_selector: str,
        new_selector: str,
        dom_hash: str = "",
        confidence: float = 1.0,
    ) -> None:
        """Append a heal event (developer can fix selectors later)."""
        entry = {
            "testCaseId": test_case_id,
            "page": page_url,
            "oldSelector": old_selector,
            "newSelector": new_selector,
            "domHash": dom_hash,
            "confidence": confidence,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        with open(self.log_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
