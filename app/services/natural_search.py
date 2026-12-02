"""Safe interpretation of short, natural-language discovery searches.

The model may suggest intent, but this module only returns bounded filter values.
It never receives or returns catalogue records, so it cannot manufacture a dish or
restaurant.  The normal recommendation endpoint remains the sole catalogue query.
"""
from __future__ import annotations

import re
import unicodedata
from decimal import Decimal, InvalidOperation
from typing import Any

from app.ai.client import call_json

SYSTEM = """Extrae filtros de una búsqueda gastronómica en español. Responde solo JSON:
{"preferencias":["string"],"restricciones":["string"],"max_price":number|null,"cerca":boolean,"confianza":number}.
No nombres restaurantes ni platos, no inventes ubicaciones ni precios. Si no hay dato, usa null o []."""

_PREFERENCE_ALIASES = {
    "mariscos": ("marisco", "mariscos", "pescado", "ceviche", "mar", "marino", "marina"),
    "pollo": ("pollo",), "pizza": ("pizza",), "sushi": ("sushi",),
    "vegano": ("vegano", "vegana"), "vegetariano": ("vegetariano", "vegetariana"),
    "postres": ("postre", "dulce"), "hamburguesas": ("hamburguesa",),
    "ligero": ("ligero", "ligera", "liviano", "liviana", "saludable", "fresco", "fresca", "ensalada"),
    "criollo": ("criollo", "criolla"), "chifa": ("chifa", "chino", "china", "china-peruana", "oriental"),
    "bebida": ("bebida", "bebeida", "refresco", "jugo", "gaseosa"),
}
_RESTRICTIONS = {"vegano", "vegetariano", "sin gluten", "sin lactosa"}


def _text(value: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", value.casefold()) if not unicodedata.combining(c))


def _price(value: object) -> float | None:
    try:
        price = Decimal(str(value))
        return float(price) if price.is_finite() and Decimal("0") <= price <= Decimal("10000") else None
    except (InvalidOperation, TypeError, ValueError):
        return None


def _clean_terms(value: object, *, allowed: set[str] | None = None) -> list[str]:
    if not isinstance(value, list):
        return []
    seen: list[str] = []
    for term in value:
        clean = " ".join(str(term).split()).casefold()[:60]
        if clean and clean not in seen and (allowed is None or clean in allowed):
            seen.append(clean)
    return seen[:6]


def extract_deterministic(query: str) -> dict[str, Any]:
    """Extract the catalogue-safe part of a food request without an AI provider.

    This is deliberately shared by the public recommender, Mercado and
    Copilot.  It gives every surface the same meaning for an explicit budget,
    dietary wording and service request even when the provider is unavailable.
    """
    normalized = _text(query)
    preferences = [name for name, aliases in _PREFERENCE_ALIASES.items() if any(re.search(r'\b' + re.escape(alias) + r'\b', normalized) for alias in aliases)]
    if re.search(r'\b(?:algo|una cosa)\s+(?:para|de)\s+tomar\b', normalized) and 'bebida' not in preferences:
        preferences.append('bebida')
    restrictions = [item for item in _RESTRICTIONS if item in normalized]
    match = re.search(r"(?:menos de|hasta|por debajo de|maximo|limite|presupuesto|tengo)\s*(?:de\s*)?(?:s/?\.?\s*)?(\d{1,5}(?:[.,]\d{1,2})?)|\bcon\s+(?:s/\.?\s*)?(\d{1,5}(?:[.,]\d{1,2})?)\s*(?:soles?\b|s/)", normalized)
    max_price = _price((match.group(1) or match.group(2)).replace(",", ".")) if match else None
    near = bool(re.search(r"\b(cerca|cercano|proximo|próximo|alrededor)\b", normalized))
    from app.services.copilot_context import interpret_filters
    shared_filters = interpret_filters([query])
    return {"preferencias": preferences, "restricciones": restrictions,
            "max_price": max_price, "cerca": near,
            "alergenos": sorted(shared_filters.allergens),
            "delivery": shared_filters.delivery,
            "abierto_ahora": shared_filters.open_now}


def interpret(query: str, *, id_usuario_actor: int = 0) -> dict[str, Any]:
    """Return sanitized filters, using deterministic extraction as a safe fallback."""
    deterministic = extract_deterministic(query)
    model = call_json(kind="natural_search_interpret", system_prompt=SYSTEM, user_prompt=query[:300],
                      entidad="busqueda", id_usuario_actor=id_usuario_actor, max_tokens=240,
                      temperature=0.0, mock_payload={})
    model_preferences = _clean_terms(model.get("preferencias"))
    # The model may refine terms, but explicit deterministic signals win on budget/location.
    preferences = list(dict.fromkeys([*deterministic["preferencias"], *model_preferences]))[:6]
    restrictions = list(dict.fromkeys([*deterministic["restricciones"], *_clean_terms(model.get("restricciones"), allowed=_RESTRICTIONS)]))
    model_price = _price(model.get("max_price"))
    mentioned_numbers = {_price(number.replace(',', '.')) for number in re.findall(r'\d{1,5}(?:[.,]\d{1,2})?', query)}
    if model_price not in mentioned_numbers:
        model_price = None
    return {"preferencias": preferences, "restricciones": restrictions,
            "max_price": deterministic["max_price"] if deterministic["max_price"] is not None else model_price,
            "cerca": deterministic["cerca"] or model.get("cerca") is True,
            "alergenos": deterministic["alergenos"],
            "delivery": deterministic["delivery"],
            "abierto_ahora": deterministic["abierto_ahora"],
            "confianza": model.get("confianza", 0.6)}
