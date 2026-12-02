"""Structured conversational filters and factual catalogue checks."""
from dataclasses import dataclass, field
from datetime import datetime, time
from zoneinfo import ZoneInfo
import re
import unicodedata


def plain(value):
    return ''.join(c for c in unicodedata.normalize('NFD', str(value or '').lower()) if unicodedata.category(c) != 'Mn')


@dataclass
class Filters:
    category: str | None = None
    dietary: set[str] = field(default_factory=set)
    allergens: set[str] = field(default_factory=set)
    delivery: bool = False
    open_now: bool = False
    cheaper: bool = False


def interpret_filters(queries):
    result = Filters()
    categories = {'fondo': 'fondo', 'plato principal': 'fondo', 'entrada': 'entrada',
                  'acompanamiento': 'acompanamiento', 'bebida': 'bebida', 'postre': 'postre',
                  'pasta': 'pasta', 'pizza': 'pizza', 'sushi': 'sushi'}
    for raw in queries:
        text = plain(raw)
        for term, category in categories.items():
            if re.search(r'\b' + re.escape(term) + r's?\b', text):
                result.category = category
        for term in ('sin gluten', 'sin lactosa', 'vegano', 'vegetariano'):
            if term in text:
                result.dietary.add(term)
        for term in ('gluten', 'lactosa', 'mani', 'mariscos', 'huevo', 'leche', 'soya', 'nueces'):
            if re.search(r'\b(?:alergi\w*\s+(?:a|al)|sin|no puedo comer)\s+(?:el |la |los |las )?' + term + r'\b', text):
                result.allergens.add(term)
        delivery_requested = bool(re.search(r'\b(delivery|domicilio|entrega a casa)\b', text))
        negated_delivery = bool(re.search(r'\b(?:sin|no quiero|no necesito)\s+(?:delivery|domicilio|entrega a casa)\b', text))
        result.delivery |= delivery_requested and not negated_delivery
        result.open_now |= bool(re.search(r'\babiert[oa]s?\s+(?:ahora|en este momento)\b', text))
        result.cheaper |= bool(re.search(r'\b(mas barato|mas economico|menor precio)\b', text))
    return result


def compatible_diet(dish, filters):
    from app.services.catalog_filters import allergen_aliases
    declared = {plain(x).strip() for x in (dish.get('restricciones_dieteticas') or [])}
    allergens = {plain(x).strip() for x in (dish.get('alergenos') or [])}
    ingredients = {plain(x).strip() for x in (dish.get('ingredientes') or [])}
    # Empty allergen arrays do not prove an allergen-free kitchen. Only explicit
    # dietary declarations can qualify an item; users must still confirm.
    required = {plain(term).strip() for term in filters.dietary}
    if not required.issubset(declared):
        return False
    for raw_allergen in filters.allergens:
        allergen = plain(raw_allergen).strip()
        if any(alias in item for alias in allergen_aliases(allergen) for item in allergens | ingredients):
            return False
        # Lactose-free does not establish absence of milk proteins.
        equivalent = {'lactosa': 'sin lactosa', 'gluten': 'sin gluten'}.get(allergen, 'sin ' + allergen)
        if equivalent not in declared:
            return False
    return True


def category_matches(dish, category):
    if not category:
        return True
    actual = plain(dish.get('categoria')).strip()
    return actual in ({'fondo', 'plato principal'} if category == 'fondo' else {category})


def opening_status(row, now=None):
    now = now or datetime.now(ZoneInfo('America/Lima'))
    def parse(value):
        if isinstance(value, time):
            return value.replace(tzinfo=None)
        try:
            return time.fromisoformat(str(value))
        except (ValueError, TypeError):
            return None
    start, end = parse(row.get('hora_apertura')), parse(row.get('hora_cierre'))
    if start is None or end is None or start == end:
        return 'unknown'
    local = now.timetz().replace(tzinfo=None)
    opened = start <= local < end if start < end else local >= start or local < end
    if not opened:
        return 'closed'
    minutes = (end.hour * 60 + end.minute - local.hour * 60 - local.minute) % (24 * 60)
    return 'closing' if minutes <= 30 else 'open'


def service_matches(row, filters):
    return not filters.delivery or row.get('modalidad_servicio') in {'delivery_only', 'dine_in_and_delivery'}
