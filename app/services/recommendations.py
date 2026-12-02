"""Deterministic, explainable restaurant recommendation before AI enrichment."""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
from math import asin, cos, radians, sin, sqrt
from typing import Any
from unicodedata import normalize as unicode_normalize
from unicodedata import combining


def _token(value: object) -> str:
    text = unicode_normalize("NFKD", str(value or ""))
    return "".join(char for char in text.casefold() if not combining(char) and (char.isalnum() or char == " ")).strip()


def _tokens(values: object) -> set[str]:
    if isinstance(values, str):
        values = values.split(",")
    return {_token(value) for value in values or [] if _token(value)} if isinstance(values, (list, tuple, set)) else set()


def _words(value: object) -> set[str]:
    """Words from free text, used to rank a real catalogue without an LLM."""
    return {word for word in _token(value).split() if len(word) > 2}


def _number(value: object, default: Decimal = Decimal("0")) -> Decimal:
    try:
        amount = Decimal(str(value))
        return amount if amount.is_finite() else default
    except (InvalidOperation, TypeError, ValueError):
        return default


def _distance_km(origin: tuple[float, float] | None, item: dict[str, Any]) -> float | None:
    if origin is None or item.get("latitud") is None or item.get("longitud") is None:
        return None
    try:
        lat1, lon1, lat2, lon2 = map(radians, (origin[0], origin[1], float(item["latitud"]), float(item["longitud"])))
    except (TypeError, ValueError):
        return None
    value = 2 * 6371.0088 * asin(sqrt(sin((lat2-lat1)/2) ** 2 + cos(lat1) * cos(lat2) * sin((lon2-lon1)/2) ** 2))
    return round(value, 2)


def rank_catalog(*, catalog: list[dict[str, Any]], preferences: list[str], restrictions: list[str], max_price: object | None = None, limit: int = 12,
                 favorite_restaurant_ids: set[int] | None = None, search_terms: list[str] | None = None,
                 origin: tuple[float, float] | None = None,
                 feedback_by_dish: dict[int, str] | None = None,
                 context: str = "") -> list[dict[str, Any]]:
    """Return only compatible catalog entries with reproducible score and reasons.

    A dietary restriction is a hard exclusion unless the item explicitly declares
    the same restriction.  The language model can only explain this shortlist;
    it cannot reintroduce excluded or invented items.
    """
    preference_tokens = _tokens(preferences)
    restriction_tokens = _tokens(restrictions)
    budget = _number(max_price, Decimal("999999999")) if max_price is not None else None
    favorites = favorite_restaurant_ids or set()
    searched = _tokens(search_terms or [])
    context_words = _words(context)
    concepts = {
        "ligero": {"ligero", "ligera", "liviano", "liviana"},
        "bebida": {"bebida", "bebidas", "jugo", "jugos", "refresco", "gaseosa", "limonada", "chicha", "agua"},
        "mariscos": {"marino", "marina", "marinos", "marinas", "mariscos", "marisco", "pescado", "pescados", "ceviche", "ceviches", "conchas", "camaron", "camarones", "langostino", "langostinos", "pulpo", "calamar"},
        "criollo": {"criollo", "criolla", "criollos", "criollas"},
        "pollo": {"pollo", "gallina"},
        "pizza": {"pizza", "pizzas"},
        "sushi": {"sushi", "maki", "makis"},
        "chifa": {"chifa", "chaufa", "wantan", "taypa", "chino", "china", "oriental"},
    }
    requested_concepts = {key for key, aliases in concepts.items() if key in preference_tokens or context_words & aliases or (key == "bebida" and "bebeida" in context_words)}
    generic_words = {'quiero', 'busco', 'buscar', 'recomienda', 'recomendar', 'dame', 'algo', 'comida', 'comidas', 'plato', 'platos', 'restaurante', 'restaurantes', 'para', 'con', 'una', 'unos', 'unas', 'por', 'que', 'sea', 'tengo', 'presupuesto', 'soles', 'sol', 'precio', 'menos', 'hasta', 'limite', 'maximo', 'barato', 'barata', 'baratos', 'baratas', 'economico', 'economica', 'caro', 'cerca', 'rico', 'rica', 'favor', 'ahora', 'hoy', 'gusta', 'gustaria'}
    generic_words.update({'abierto', 'abierta', 'abiertos', 'abiertas', 'delivery', 'domicilio', 'entrega', 'casa', 'momento', 'este', 'tan', 'mas', 'sin', 'gluten', 'lactosa', 'vegano', 'vegana', 'vegetariano', 'vegetariana', 'comer', 'pedir', 'cuesta', 'cuesten', 'ofrecen', 'tengan', 'tenga', 'tiene', 'tienen', 'alguna', 'algun', 'recomiendame', 'platillo', 'platillos', 'precios', 'preciois', 'reciois', 'cuanto', 'cuestan', 'vale', 'valen', 'hay', 'opciones', 'opcion', 'ver', 'dime', 'mostrar', 'muestra', 'comidas', 'economicos', 'economicas', 'puedes', 'podrias', 'quisiera', 'necesito', 'encontrar', 'encuentra', 'buscame', 'saber', 'todos', 'todas', 'alguno', 'donde', 'deseo', 'entre'})
    specific_words = {word for word in context_words if word not in generic_words and not word.isdigit()}
    from app.services.copilot_context import interpret_filters
    allergen_terms = interpret_filters([context]).allergens
    if allergen_terms:
        specific_words -= allergen_terms | {'soy', 'alergia', 'alergico', 'alergica', 'alergias', 'puedo', 'proteina', 'proteinas'}
    if requested_concepts:
        specific_words -= set().union(*(concepts[key] for key in requested_concepts))
    if 'bebida' in requested_concepts and 'tomar' in context_words:
        specific_words.discard('tomar')
    feedback = feedback_by_dish or {}
    ranked: list[dict[str, Any]] = []
    for item in catalog:
        if not isinstance(item, dict) or not isinstance(item.get("id"), int):
            continue
        if feedback.get(item["id"]) == "no_me_interesa":
            continue
        dietary = _tokens(item.get("restricciones"))
        tags = _tokens([item.get("nombre"), item.get("restaurante"), item.get("categoria"), *(item.get("etiquetas") or [])]) | dietary
        if restriction_tokens and not restriction_tokens.issubset(dietary):
            continue
        price = _number(item.get("precio"))
        if budget is not None and price > budget:
            continue
        score = Decimal("20")
        reasons: list[str] = ["Disponible en el catálogo actual"]
        matches = preference_tokens & tags
        if matches:
            score += Decimal(min(45, 15 * len(matches)))
            reasons.append("Coincide con tus preferencias: " + ", ".join(sorted(matches)[:3]))
        if restriction_tokens:
            score += Decimal("25")
            reasons.append("Cumple tus restricciones alimentarias declaradas")
        rating = max(Decimal("0"), min(Decimal("5"), _number(item.get("calificacion"))))
        if rating:
            score += rating * Decimal("2")
            reasons.append(f"Valoración registrada: {rating:.1f}/5")
        if item.get("id_restaurante") in favorites:
            score += Decimal("8")
            reasons.append("Pertenece a un restaurante que guardaste en favoritos")
        if feedback.get(item["id"]) == "me_interesa":
            score += Decimal("10")
            reasons.append("Marcaste esta opción como de interés")
        searchable = _tokens([item.get("nombre"), item.get("restaurante"), item.get("categoria"), *(item.get("etiquetas") or [])])
        history_matches = searched & searchable
        if history_matches:
            score += Decimal(min(12, 4 * len(history_matches)))
            reasons.append("Coincide con tus búsquedas anteriores: " + ", ".join(sorted(history_matches)[:3]))
        item_words = _words(" ".join(str(item.get(key) or "") for key in ("nombre", "categoria", "descripcion")))
        item_words |= _words(" ".join(str(tag) for tag in (item.get("etiquetas") or [])))
        if 'chifa' in requested_concepts:
            item_words |= _words(item.get('restaurante_cocina'))
        dish_name = _token(item.get('nombre'))
        if any(term in dish_name for term in ('huancaina', 'lomo saltado', 'aji de gallina', 'arroz con pollo', 'seco de cabrito', 'tacu tacu', 'causa limena')):
            item_words.add('criollo')
        # A side salad or a fresh ingredient does not make the main dish light.
        if "ligero" in requested_concepts and "ensalada" in _words(item.get("nombre")) and not ({"frita", "frito", "broaster"} & _words(item.get("nombre"))):
            item_words.add("ligero")
        if requested_concepts and not all(item_words & concepts[key] for key in requested_concepts):
            continue
        if specific_words and not all(any(query_word == item_word or (len(query_word) >= 5 and query_word[:5] == item_word[:5]) for item_word in item_words) for query_word in specific_words):
            continue
        context_matches = {query_word for query_word in context_words if any(query_word == item_word or query_word[:5] == item_word[:5] for item_word in item_words)}
        if context_matches:
            score += Decimal(min(32, 8 * len(context_matches)))
            reasons.append("Coincide con tu búsqueda: " + ", ".join(sorted(context_matches)[:4]))
        if item.get("promocion"):
            score += Decimal("6")
            reasons.append("Tiene una promoción vigente registrada")
        distance = _distance_km(origin, item)
        if distance is not None:
            score += Decimal(str(max(0, 10 - min(distance, 10))))
            if distance <= 10:
                reasons.append(f"A {distance:.1f} km de tu ubicación")
        ranked.append({**item, "distancia_km": distance, "puntaje_determinista": float(min(score, Decimal("100"))), "razones_deterministas": reasons})
    cheap_requested = bool(context_words & {'barato', 'barata', 'baratos', 'baratas', 'economico', 'economica', 'economicos', 'economicas'})
    if cheap_requested:
        ranked.sort(key=lambda row: (_number(row.get('precio'), Decimal('Infinity')), -row['puntaje_determinista'], str(row.get('nombre', '')).casefold(), row['id']))
    else:
        ranked.sort(key=lambda row: (-row["puntaje_determinista"], str(row.get("nombre", "")).casefold(), row["id"]))
    return ranked[:max(1, min(limit, 30))]
