"""Grounded restaurant recommendations; public catalogue only, no model-invented names."""
import re
import unicodedata
from decimal import Decimal, InvalidOperation


def normalized(value):
    return ''.join(c for c in unicodedata.normalize('NFD', str(value or '').lower()) if unicodedata.category(c) != 'Mn')


def wants_restaurants(message, history):
    text = normalized(message)
    explicit = bool(re.search(r'recomiend|recomenda|donde (?:comer|cenar|almorzar)|busco.*(?:restaurante|comida)|(?:ver|muestra|lista|que|cuales|hay).*restaurante|\b(?:plato|comida|liger|marisc|cevich|pizza|pollo|sushi|crioll|chifa|hamburg|postre|presupuesto|limite|barat)\b', text))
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
    from app.repositories.platos import PlatosRepository
    rows = [r for r in RestaurantModel.list_published(limit=None)
            if r.get('estado_publicacion') == 'published' and not r.get('suspendido')
            and not r.get('rechazado') and r.get('estado') not in ('inactive', 'pending_review', 'suspended')]
    queries = [normalized(t['content']) for t in history if t['role'] == 'user'] + [normalized(message)]
    wants_light = any(re.search(r'\b(?:liger[oa]|livian[oa])\b', q) for q in queries)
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
    # A budget means the price of an orderable dish, never the historical
    # average price of a whole restaurant.  Only this repository includes the
    # public/menu/stock checks required for a customer recommendation.
    try:
        dishes = PlatosRepository.list_recomendables()
    except Exception:
        # Discovery remains usable while a menu table is being prepared; this
        # fallback does not manufacture a result and keeps older deployments up.
        dishes = []
    requested_words = {word for word in re.findall(r"[a-z]{4,}", normalized(' '.join(queries)))
                       if word not in {'quiero', 'algo', 'menos', 'hasta', 'limite', 'cerca', 'soles', 'plato', 'comida', 'recomiendame'}}
    selected_dishes = []
    for dish in dishes:
        dish_text = normalized(' '.join(str(dish.get(key) or '') for key in ('nombre', 'descripcion', 'categoria', 'restaurante_nombre')) + ' ' + ' '.join(dish.get('etiquetas') or []))
        if wants_light:
            words = set(re.findall(r'[a-z]+', normalized(' '.join(str(dish.get(k) or '') for k in ('nombre', 'descripcion', 'categoria')) + ' ' + ' '.join(dish.get('etiquetas') or []))))
            title = set(re.findall(r'[a-z]+', normalized(dish.get('nombre'))))
            if not (words & {'ligero', 'ligera', 'liviano', 'liviana'} or ('ensalada' in title and not title & {'pollo', 'frito', 'frita'})):
                continue
        restaurant = next((row for row in rows if row.get('id_restaurante') == dish.get('id_restaurante')), None)
        address = normalized(' '.join(str((restaurant or {}).get(key) or '') for key in ('distrito', 'direccion')))
        if location and location not in address:
            continue
        if cuisine and cuisine not in dish_text:
            continue
        price = money(dish.get('precio'))
        if ceiling is not None and (price is None or price > ceiling):
            continue
        if restaurant:
            score_text = normalized(' '.join(str(dish.get(key) or '') for key in ('nombre', 'descripcion', 'categoria', 'restaurante_nombre')))
            score = sum(word in score_text for word in requested_words)
            if 'liger' in normalized(' '.join(queries)) and any(word in score_text for word in ('ensalada', 'fresco', 'ligero', 'saludable')):
                score += 3
            selected_dishes.append((dish, restaurant, score))
    if selected_dishes:
        selected_dishes.sort(key=lambda item: (-item[2], money(item[0].get('precio')) or Decimal('999999'), -(money(item[1].get('calificacion')) or Decimal(0)), str(item[0].get('nombre') or '')))
        cards, lines, seen_restaurants = [], [], set()
        for dish, row, _score in selected_dishes:
            rid = row.get('id_restaurante')
            # Keep the chat short, but show different restaurants when possible.
            if rid in seen_restaurants and len(seen_restaurants) < 3:
                continue
            seen_restaurants.add(rid)
            dish_price = money(dish.get('precio'))
            card = {'name': str(row.get('nombre') or 'Restaurante')[:120], 'district': str(row.get('distrito') or '')[:120],
                    'cuisine': str(row.get('tipo_cocina') or dish.get('categoria') or '')[:100],
                    'price': str(dish_price) if dish_price is not None else None,
                    'dish': str(dish.get('nombre') or '')[:120], 'dish_price': str(dish_price) if dish_price is not None else None,
                    'rating': str(money(row.get('calificacion'))) if money(row.get('calificacion')) is not None else None,
                    'url': f"/negocio/{int(rid)}"}
            cards.append(card)
            lines.append(f"{card['name']}: {card['dish']} (S/ {card['dish_price']})")
            if len(cards) >= 3:
                break
        reply = 'Estas coincidencias usan precios de platos disponibles en el catálogo actual:\n' + '\n'.join(f'{i + 1}. {line}.' for i, line in enumerate(lines))
        return {'success': True, 'reply': reply, 'restaurants': cards, 'source': 'public_dish_catalog',
                'filters': {'location': location, 'cuisine': cuisine, 'max_price': str(ceiling) if ceiling is not None else None}}

    selected = []
    for row in rows if ceiling is None and not cuisine and not wants_light else []:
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
