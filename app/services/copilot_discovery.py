"""Grounded restaurant recommendations; public catalogue only, no model-invented names."""
import re
import unicodedata
from decimal import Decimal, InvalidOperation


def normalized(value):
    return ''.join(c for c in unicodedata.normalize('NFD', str(value or '').lower()) if unicodedata.category(c) != 'Mn')


def wants_restaurants(message, history):
    text = normalized(message)
    explicit = bool(re.search(r'recomiend|recomenda|donde (?:comer|cenar|almorzar)|busco.*(?:restaurante|comida)|(?:ver|muestra|lista|que|cuales|hay).*restaurante', text))
    if explicit and not re.search(r'(?:mi carta|mi negocio|promocion|descripcion)', text):
        return True
    prior = [turn['content'] for turn in history if turn['role'] == 'user']
    followup = re.search(r'^(?:y |en |vivo |estoy |soy de |mejor |prefiero |crioll|marisc|italian|con |sin |hasta |menos |mi presupuesto|barat|econom|otra|mas |solo )', text)
    return bool(followup and any(wants_restaurants(turn, []) for turn in prior[-3:]))


def money(value):
    try:
        parsed = Decimal(str(value))
        return parsed if parsed.is_finite() and parsed >= 0 else None
    except (InvalidOperation, TypeError, ValueError):
        return None


def recommend_restaurants(message, history):
    from app.models.restaurant import RestaurantModel
    rows = [r for r in RestaurantModel.list_published(limit=500)
            if r.get('estado_publicacion') == 'published' and not r.get('suspendido')
            and not r.get('rechazado') and r.get('estado') not in ('inactive', 'pending_review', 'suspended')]
    queries = [normalized(t['content']) for t in history if t['role'] == 'user'] + [normalized(message)]
    location, cuisine, ceiling = '', '', None
    cuisines = {'crioll': 'crioll', 'marisc': 'marisc', 'cevich': 'cevich', 'italian': 'italian',
                'pizza': 'pizza', 'chifa': 'chifa', 'parrill': 'parrill', 'polleria': 'pollo',
                'vegetarian': 'vegetarian', 'vegan': 'vegan', 'japones': 'japones'}
    for query in queries:
        match = re.search(r'\ben\s+(?:(?:la )?(?:ciudad|zona|distrito)\s+de\s+)?([a-z ]+?)(?=\s+(?:con|por|hasta|de menos|y que|que cueste)\b|[,.!?]|$)', query)
        if match:
            location = match[1].strip()
        for word, stem in cuisines.items():
            if word in query:
                cuisine = stem
        price = re.search(r'(?:hasta|menos de|maximo|presupuesto(?: de)?)\s*(?:s/\.?\s*)?(\d+(?:[.,]\d+)?)', query)
        if price:
            ceiling = money(price[1].replace(',', '.'))
    selected = []
    for row in rows:
        address = normalized(' '.join(str(row.get(k) or '') for k in ['distrito', 'direccion']))
        description = normalized(' '.join(str(row.get(k) or '') for k in ['nombre', 'tipo_cocina', 'descripcion']))
        price = money(row.get('precio_promedio'))
        if location and location not in address:
            continue
        if cuisine and cuisine not in description:
            continue
        if ceiling is not None and (price is None or price > ceiling):
            continue
        selected.append(row)
    selected.sort(key=lambda r: (-(money(r.get('calificacion')) or Decimal(0)), str(r.get('nombre') or '')))
    cards, lines = [], []
    for row in selected[:3]:
        name = str(row.get('nombre') or 'Restaurante')[:120]
        district = str(row.get('distrito') or '')[:120]
        price = money(row.get('precio_promedio'))
        rating = money(row.get('calificacion'))
        card = {'name': name, 'district': district, 'cuisine': str(row.get('tipo_cocina') or '')[:100],
                'price': str(price) if price is not None else None, 'rating': str(rating) if rating is not None else None,
                'url': f"/negocio/{int(row['id_restaurante'])}"}
        cards.append(card)
        details = [name, f'en {district}' if district else '', f'precio promedio de {price} soles' if price is not None else '']
        lines.append('. '.join(part for part in details if part))
    if cards:
        reply = 'Estas opciones están publicadas en SmartResto:\n' + '\n'.join(f'{i + 1}. {line}.' for i, line in enumerate(lines))
        reply += '\nPuedes abrir su carta. Los precios son promedios registrados; la publicación no confirma que estén abiertos ahora.'
    elif rows:
        reply = 'No encontré restaurantes publicados que coincidan con esos filtros. Puedes cambiar la zona, el tipo de cocina o el presupuesto.'
    else:
        reply = 'Todavía no hay restaurantes publicados disponibles para recomendar en SmartResto.'
    return {'success': True, 'reply': reply, 'restaurants': cards, 'source': 'public_catalog',
            'filters': {'location': location, 'cuisine': cuisine, 'max_price': str(ceiling) if ceiling is not None else None}}
