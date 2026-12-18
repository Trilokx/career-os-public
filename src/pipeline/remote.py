from __future__ import annotations

import json
import re
from typing import Any


def classify_remote(location: str, description: str, is_remote: Any, raw: Any = None) -> tuple[str, list[str]]:
    loc = (location or "").lower()
    text = f"{loc}\n{description or ''}\n{json.dumps(raw or {}, default=str)[:10000]}".lower()
    evidence: list[str] = []
    if re.search(r"\bhybrid\b|[1-5]\s+days?\s+(?:in|at)\s+(?:the\s+)?office", text):
        return "hybrid", ["hybrid/office-days language"]
    if re.search(r"\bon[- ]?site\b|\bonsite\b", loc):
        return "onsite", [f"location: {location}"]
    if re.search(r"worldwide|work from anywhere|anywhere in the world|global remote", loc):
        evidence.append("explicit worldwide/work-from-anywhere language")
        return "worldwide", evidence
    if re.search(r"\b(?:us|u\.s\.|usa|united states)[ -]?(?:only|based)|must (?:reside|be based) in (?:the )?(?:us|united states)", text):
        return "country_locked", ["US-only residency language"]
    # A source-level remote flag does not erase a concrete geographic location.
    if is_remote is True and loc.strip() and not re.search(r"remote|worldwide|anywhere|multiple|global|emea|europe|eu\b", loc):
        return "country_locked", [f"remote source flag with specific location: {location}"]
    if "remote" in loc and not re.fullmatch(r"\s*remote\s*", loc) and not re.search(r"emea|europe|eu\b|worldwide|anywhere|global", loc):
        return "country_locked", [f"remote location is geographically qualified: {location}"]
    region_match = re.search(r"\b(emea|europe|eu|apac|americas|latam|south america|north america)\b", f"{loc}\n{description.lower()[:300]}")
    if region_match and (is_remote is True or "remote" in loc):
        region = region_match.group(1)
        if region in {"emea", "europe", "eu"}:
            return "multi_country", [f"explicit remote region: {region}"]
        return "region_locked", [f"explicit remote region: {region}"]
    specific_location = bool(loc.strip() and not re.search(r"remote|worldwide|anywhere|global|multiple|emea|europe|eu\b", loc))
    looks_like_country_list = loc.count(",") >= 3 or loc.count("🇦") + loc.count("🇧") + loc.count("🇨") >= 2
    if specific_location and not looks_like_country_list:
        if is_remote is True:
            return "country_locked", [f"remote source flag with specific location: {location}"]
        return "unknown", [f"specific location conflicts with broad remote evidence: {location}"]
    if re.search(r"multiple countries|multi-country|across (?:the )?(?:eu|europe)|remote.*(?:emea|europe)", text):
        evidence.append("explicit multi-country/region language")
        return "multi_country", evidence
    if re.search(r"remote[^\n]{0,60}\b(?:uk|canada|germany|netherlands|spain|france)\b|must (?:reside|be based) in", text):
        return "country_locked", ["country-specific remote language"]
    if re.search(r"remote[^\n]{0,60}\b(?:emea|eu|europe|apac|americas)\b", text):
        return "region_locked", ["region-specific remote language"]
    if re.search(r"worldwide|work from anywhere|anywhere in the world|global remote", text):
        evidence.append("explicit worldwide/work-from-anywhere language")
        return "worldwide", evidence
    if is_remote is True or re.search(r"\bremote\b|distributed team|home[- ]based", loc):
        return "remote", ["source remote flag/location"]
    return "unknown", []
