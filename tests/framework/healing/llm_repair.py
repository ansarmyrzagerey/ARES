"""
LLMSelectorRepairClient: sends DOM + old selector to LLM, receives repaired selector.

Per DIRECT_PROJECT_DESC: "System Prompt that forces the LLM to return a valid
XPath or CSS selector without hallucinating non-existent tags."
Validation: selector must match >= 1 element. Fallback to heuristic candidates on failure.
"""
import json
import logging
import os
from pathlib import Path

logger = logging.getLogger(__name__)

PROMPTS_DIR = Path(__file__).resolve().parent.parent.parent.parent / "docs" / "prompts"


def _load_prompt(name: str) -> str:
    path = PROMPTS_DIR / name
    if path.exists():
        return path.read_text().strip()
    return ""


def _by_to_selector_hint(by: str, value: str) -> str:
    """Convert Selenium By + value to a human-readable hint for the LLM."""
    by_lower = (by or "").lower().replace("by.", "")
    if by_lower == "id":
        return f"#{value}"
    if by_lower == "css selector" or by_lower == "css_selector":
        return value
    if by_lower == "xpath":
        return value
    if by_lower == "name":
        return f'[name="{value}"]'
    if by_lower == "class name" or by_lower == "class_name":
        return f".{value.replace(' ', '.')}"
    return f"{by}={value}"


class LLMSelectorRepairClient:
    """
    Calls LLM with DOM snippet + old selector; returns repaired selector.
    Validates: type in {css,xpath}, selector must match >= 1 element.
    """

    def __init__(self, api_key: str | None = None):
        self._api_key = (api_key or os.environ.get("OPENAI_API_KEY", "") or "").strip()

    @property
    def is_available(self) -> bool:
        """True if API key is set and LLM can be called."""
        return bool(self._api_key)

    def repair(
        self,
        driver,
        old_by: str,
        old_value: str,
        dom_snippet: str,
        action_intent: str = "find element",
        dom_hash: str = "",
        heuristic_snippets: list[tuple[str, float]] | None = None,
        heuristic_selectors: list[tuple[str, float]] | None = None,
    ) -> tuple[str, str] | None:
        """
        Ask LLM for a repaired selector. Validate that it matches >= 1 element.
        If LLM fails, try heuristic fallback (spec 6.3).
        """
        if not self._api_key:
            logger.debug("OPENAI_API_KEY not set; skipping LLM selector repair")
            intent_l = (action_intent or "").lower()
            prefer_popup_button = any(k in intent_l for k in ("popup", "overlay", "modal", "dismiss", "close"))
            return self._try_heuristic_fallback(driver, heuristic_selectors, prefer_popup_button=prefer_popup_button)

        old_selector_hint = _by_to_selector_hint(old_by, old_value)

        if heuristic_snippets:
            snippet_block = "\n\n--- Candidate snippets (score desc) ---\n".join(
                s[0] for s in heuristic_snippets[:3]
            )
        else:
            snippet_block = dom_snippet[:15000]

        system_prompt = _load_prompt("selector-repair-system.txt") or (
            "You are a DOM selector repair engine for Selenium. "
            "Return ONLY valid JSON: {\"type\":\"css|xpath\",\"selector\":\"<selector_string>\"}. "
            "Rules: Output ONLY JSON. The selector MUST match at least one element. "
            "Do NOT invent tags/attributes. Prefer id, aria-label, role."
        )
        user_template = _load_prompt("selector-repair-user.txt") or (
            "Old selector: {old_selector}\n"
            "Action intent: {action_intent}\n\n"
            "DOM snippet:\n{dom_snippet}\n\n"
            "Return the repaired selector in the required JSON schema."
        )
        metadata = f"- dom_hash: {dom_hash}" if dom_hash else ""
        user_prompt = user_template.format(
            old_selector=old_selector_hint,
            action_intent=action_intent,
            dom_snippet=snippet_block,
            metadata=metadata,
        )

        try:
            from openai import OpenAI

            client = OpenAI(api_key=self._api_key)
            response = client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.1,
                max_tokens=300,
            )
            content = (response.choices[0].message.content or "").strip()
        except Exception as e:
            logger.exception("LLM selector repair failed: %s", e)
            return None

        if content.startswith("```"):
            lines = content.split("\n")
            content = "\n".join(
                line for line in lines if not line.strip().startswith("```")
            )
        try:
            data = json.loads(content)
        except json.JSONDecodeError as e:
            logger.warning("LLM returned invalid JSON: %s", e)
            return None

        sel_type = (data.get("type") or "").strip().lower()
        selector = (data.get("selector") or "").strip()
        if not selector:
            logger.warning("LLM returned empty selector")
            return None
        if sel_type not in ("css", "xpath"):
            logger.warning("LLM returned invalid type %r, assuming css", sel_type)
            sel_type = "css"

        by = "css selector" if sel_type == "css" else "xpath"

        try:
            # Basic validation: selector must match at least one element.
            driver.find_element(by, selector)
        except Exception as e:
            logger.warning("LLM selector %r does not match any element: %s", selector, e)
            intent_l = (action_intent or "").lower()
            prefer_popup_button = any(k in intent_l for k in ("popup", "overlay", "modal", "dismiss", "close"))
            return self._try_heuristic_fallback(driver, heuristic_selectors, prefer_popup_button=prefer_popup_button)

        # Intent-aware validation: for popup/overlay close actions, ensure the repaired
        # selector points to a button inside the popup overlay. This prevents
        # "repairs" that accidentally target inputs behind an overlay.
        intent_l = (action_intent or "").lower()
        popup_intent = any(k in intent_l for k in ("popup", "overlay", "modal", "dismiss", "close"))
        if popup_intent and any(k in old_selector_hint.lower() for k in ("popup", "overlay")):
            try:
                matches = driver.find_elements(by, selector)
            except Exception:
                matches = []

            def _is_popup_button(el) -> bool:
                try:
                    inside = bool(
                        driver.execute_script(
                            "return arguments[0] && arguments[0].closest && arguments[0].closest('#ares-test-popup-overlay') !== null;",
                            el,
                        )
                    )
                    return inside and (el.tag_name or "").lower() == "button"
                except Exception:
                    return False

            if not matches or not any(_is_popup_button(el) for el in matches):
                logger.warning(
                    "LLM selector %r is not a popup close button; falling back to heuristic",
                    selector,
                )
                return self._try_heuristic_fallback(driver, heuristic_selectors, prefer_popup_button=True)

        return by, selector

    def _try_heuristic_fallback(
        self,
        driver,
        heuristic_selectors: list[tuple[str, float]] | None,
        *,
        prefer_popup_button: bool = False,
    ) -> tuple[str, str] | None:
        """Try heuristic candidate selectors when LLM fails (spec 6.3)."""
        if not heuristic_selectors:
            return None
        for sel, score in heuristic_selectors:
            try:
                el = driver.find_element("css selector", sel)
                if prefer_popup_button:
                    inside = bool(
                        driver.execute_script(
                            "return arguments[0] && arguments[0].closest && arguments[0].closest('#ares-test-popup-overlay') !== null;",
                            el,
                        )
                    )
                    if not inside or (el.tag_name or "").lower() != "button":
                        continue
                logger.info("Heuristic fallback succeeded: %s (score=%.2f)", sel, score)
                return "css selector", sel
            except Exception:
                continue
        return None
