"""Shared, conservative filters over available catalogue dishes."""
from decimal import Decimal, InvalidOperation
import unicodedata


def plain(value):
    return ''.join(c for c in unicodedata.normalize('NFKD', str(value or '').casefold()) if not unicodedata.combining(c))


def amount(value):
    if value in (None, ''):
        return None
    try:
        number = Decimal(str(value))
        if not number.is_finite() or number < 0:
            raise InvalidOperation
        return number
    except (InvalidOperation, ValueError, TypeError):
        raise ValueError('El precio debe ser un número válido y no negativo.') from None


def allergen_aliases(value):
    term = plain(value).strip()
    groups = (
        {'gluten', 'trigo', 'cebada', 'centeno'},
        {'lactosa', 'leche', 'lacteos', 'queso', 'crema', 'nata', 'mantequilla', 'yogur', 'yogurt', 'suero', 'caseina', 'manjar'},
        {'mani', 'cacahuate', 'cacahuete'},
        {'mariscos', 'marisco', 'camaron', 'langostino', 'crustaceos'},
    )
    return next((group for group in groups if term in group), {term})


def filter_dishes(rows, *, minimum=None, maximum=None, category='', cuisine='', dietary='', allergen='', allergen_mode=''):
    minimum, maximum = amount(minimum), amount(maximum)
    if minimum is not None and maximum is not None and minimum > maximum:
        raise ValueError('El precio mínimo no puede superar el máximo.')
    if allergen_mode not in ('', 'contains', 'avoid'):
        raise ValueError('Filtro de alérgenos inválido.')
    if allergen_mode and not allergen:
        raise ValueError('Selecciona un alérgeno.')
    result = []
    for row in rows:
        price = amount(row.get('precio'))
        if (minimum is not None or maximum is not None) and price is None:
            continue
        if minimum is not None and price < minimum or maximum is not None and price > maximum:
            continue
        if category and plain(row.get('categoria')).strip() != plain(category).strip():
            continue
        if cuisine and plain(cuisine).strip() not in plain(row.get('restaurante_cocina')):
            continue
        declared = {plain(x).strip() for x in (row.get('restricciones_dieteticas') or [])}
        allergens = {plain(x).strip() for x in (row.get('alergenos') or [])}
        ingredients = {plain(x).strip() for x in (row.get('ingredientes') or [])}
        if dietary:
            diet = plain(dietary).strip()
            if diet == 'sin lactosa orientativa':
                # Missing information is unknown, not proof of absence. This is
                # a discovery aid only; the interface explicitly asks users to confirm.
                dairy = {'lactosa', 'leche', 'lacteo', 'queso', 'crema', 'nata', 'mantequilla', 'yogur', 'yogurt', 'suero', 'caseina', 'manjar'}
                text = ' '.join([plain(row.get('nombre')), plain(row.get('descripcion')), *ingredients, *allergens])
                if any(term in text for term in dairy):
                    continue
            else:
                forms = {'vegano': {'vegano', 'vegana'}, 'vegetariano': {'vegetariano', 'vegetariana'}}.get(diet, {diet})
                if not declared.intersection(forms):
                    continue
                if diet.startswith('sin ') and any(alias in entry for alias in allergen_aliases(diet[4:]) for entry in allergens | ingredients):
                    continue
        if allergen_mode:
            key = plain(allergen).strip()
            mentioned = any(alias in entry for alias in allergen_aliases(key) for entry in allergens | ingredients)
            if allergen_mode == 'contains' and not mentioned:
                continue
            if allergen_mode == 'avoid' and (mentioned or ('sin ' + key) not in declared):
                continue
        result.append(row)
    return result
