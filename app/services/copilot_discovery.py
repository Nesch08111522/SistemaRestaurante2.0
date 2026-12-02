"""Grounded restaurant recommendations; public catalogue only, no model-invented names."""
import re
import unicodedata
from decimal import Decimal, InvalidOperation


def normalized(value):
    return ''.join(c for c in unicodedata.normalize('NFD', str(value or '').lower()) if unicodedata.category(c) != 'Mn')


def wants_restaurants(message, history):
    text = normalized(message).lstrip(' ¿¡?!')
    explicit = bool(re.search(r'recomiend|recomenda|donde (?:comer|cenar|almorzar|queda|hay|encontrar)|(?:busco|quiero|muestra|ver|hay|tienen|encuentro|ofrecen|que|cuales).*(?:restaurante|plato|comida|comer|ceviche|pollo|pizza|bebida|marisco)|\b(?:restaurantes?|comidas?|bebidas?|precios?|ubicacion|direccion|cerca|liger[oa]|marisc\w*|cevich\w*|pizza|pollo|sushi|papa|huancaina|crioll\w*|chifa|chin[oa]|hamburg\w*|postre\w*|presupuesto|barat\w*)\b', text))
    if explicit and not re.search(r'(?:mi carta|mi negocio|mis platos|mis ventas|promocion|moderacion|pendiente|descripcion)', text):
        return True
    prior = [turn['content'] for turn in history if turn['role'] == 'user']
    followup = re.search(r'^(?:y |pero |no hay |hay algo |en |vivo |estoy |soy de |mejor |prefiero |crioll|marisc|italian|con |sin |hasta |menos |mi presupuesto|barat|econom|otra|mas |solo )', text)
    return bool(followup and any(wants_restaurants(turn, []) for turn in prior[-3:]))


def money(value):
    try:
        parsed = Decimal(str(value))
        return parsed if parsed.is_finite() and parsed >= 0 else None
    except (InvalidOperation, TypeError, ValueError):
        return None


def matches_cuisine(cuisine, dish, restaurant=None):
    """Match declared dish metadata, never infer cuisine from the restaurant."""
    name = normalized(dish.get('nombre'))
    fields = normalized(' '.join(str(dish.get(key) or '') for key in ('nombre', 'descripcion', 'categoria')) + ' ' + ' '.join(dish.get('etiquetas') or []))
    if cuisine == 'marisc':
        return bool(re.search(r'\b(?:mariscos?|marin[oa]s?|ceviches?|pescados?|camarones?|pulpos?|calamares?|conchas?)\b', fields))
    if cuisine == 'crioll':
        return 'crioll' in fields or any(re.search(r'\b' + re.escape(name_part) + r'\b', name) for name_part in (
            'aji de gallina', 'lomo saltado', 'papa a la huancaina', 'arroz con pollo', 'seco de cabrito', 'tacu tacu', 'causa limena', 'carapulcra',
        ))
    if cuisine == 'chifa':
        declared_cuisine = normalized((restaurant or {}).get('tipo_cocina'))
        return bool(re.search(r'\b(?:chifa|chin[oa]|oriental|chaufa|wantan|taypa)\b', fields + ' ' + declared_cuisine))
    return cuisine in fields


def _accompaniment(dish):
    """Prefer full dishes over explicitly named side dishes in broad searches."""
    category = normalized(dish.get('categoria'))
    name = normalized(dish.get('nombre'))
    return bool(re.search(r'\b(guarnicion|acompanamiento|extra|adicional|salsa|bebidas?|infusiones?|postres?)\b', category) or
                re.search(r'\b(arroz blanco|papas fritas|porcion de arroz|salsa extra|infusion|limonada|chicha|gaseosa|te jazmin|postre)\b', name))


def _budget(query):
    """Recognize an explicit amount without treating arbitrary numbers as money."""
    patterns = (
        r'(?:hasta|menos de|maximo|limite(?: de)?|presupuesto(?: de)?|por menos de|tengo)\s*(?:s/\.?\s*)?(\d+(?:[.,]\d{1,2})?)',
        r'\bcon\s+(?:s/\.?\s*)?(\d+(?:[.,]\d{1,2})?)\s*(?:soles?|s/\.?)\b',
        r'\bcon\s+s/\.?\s*(\d+(?:[.,]\d{1,2})?)',
    )
    for pattern in patterns:
        match = re.search(pattern, query)
        if match:
            return money(match[1].replace(',', '.'))
    return None


def recommend_restaurants(message, history, origin=None):
    from app.models.restaurant import RestaurantModel
    from app.repositories.platos import PlatosRepository
    rows = [r for r in RestaurantModel.list_published(limit=None)
            if r.get('estado_publicacion') == 'published' and not r.get('suspendido')
            and not r.get('rechazado') and r.get('estado') not in ('inactive', 'pending_review', 'suspended')]
    current = normalized(message).strip().lstrip('¿¡?! ')
    # Only an elliptical follow-up carries the previous search. A fresh request
    # such as "restaurantes cerca" starts with no inherited cuisine or budget.
    continuation = bool(re.match(r'^(?:pero\s+|no hay\s+|hay algo\s+|y\s+(?:en|con|por|hasta|sin|cerca|que|cuales|otro|precios|cuanto)|en\s+|vivo\s+|estoy\s+en\s+|soy de\s+|hasta\s+|menos de\s+|mi presupuesto\b)', current))
    prior = [normalized(t['content']) for t in history if t['role'] == 'user']
    queries = (prior[-3:] if continuation and any(wants_restaurants(q, []) for q in prior[-3:]) else []) + [current]
    from app.services.copilot_context import interpret_filters, compatible_diet, category_matches, opening_status, service_matches
    filters = interpret_filters(queries)
    forget_budget = bool(re.search(r'\b(?:olvida|olvidar|sin|quita|ignora|elimina|no (?:consideres|tengas en cuenta))\b.{0,35}\b(?:presupuesto|limite)\b', current))
    named_ids = {row['id_restaurante'] for row in rows if len(normalized(row.get('nombre'))) >= 3 and normalized(row.get('nombre')) in queries[-1]}
    wants_light = any(re.search(r'\b(?:liger[oa]|livian[oa])\b', q) for q in queries)
    location, cuisine, ceiling = '', '', None
    cuisines = {'crioll': 'crioll', 'marisc': 'marisc', 'marino': 'marisc', 'marina': 'marisc', 'cevich': 'cevich', 'italian': 'italian',
                'pizza': 'pizza', 'chifa': 'chifa', 'china': 'chifa', 'chino': 'chifa', 'oriental': 'chifa', 'parrill': 'parrill', 'pollo': 'pollo', 'hamburg': 'hamburg', 'postre': 'postre', 'sushi': 'sushi', 'bebida': 'bebida',
                'vegetarian': 'vegetarian', 'vegan': 'vegan', 'japones': 'japones'}
    for query in queries:
        match = re.search(r'\ben\s+(?:(?:la )?(?:ciudad|zona|distrito)\s+de\s+)?([a-z ]+?)(?=\s+(?:con|por|hasta|de menos|y que|que cueste)\b|[,.!?]|$)', query)
        if match:
            location = match[1].strip()
        for word, stem in cuisines.items():
            if word in query:
                cuisine = stem
        # Use the same deterministic extractor as Inicio and Mercado.  This
        # path is provider-free, so a failing OpenRouter call cannot make
        # Copilot interpret a stated amount differently.
        from app.services.natural_search import extract_deterministic
        raw_price = extract_deterministic(query).get('max_price')
        # Keep the stable public representation ("30", not "30.0") while
        # accepting fractional prices from the shared extractor.
        price = money(int(raw_price) if isinstance(raw_price, float) and raw_price.is_integer() else raw_price)
        if price is not None:
            ceiling = price
    if forget_budget:
        ceiling = None
    specific_intent = bool(re.search(r'\b(?:papa|huancaina)\b|\bpollo\s+a\s+la\s+brasa\b', current))
    restaurant_request = bool(re.search(r'\b(?:restaurantes?|chifas?|cevicherias?|pollerias?)\b', current)) and not specific_intent and not re.search(r'\b(?:platos?|comida que|precio de plato)\b', current)
    if restaurant_request and ceiling is None and not wants_light and not filters.dietary and not filters.allergens:
        from app.services.recommendations import _distance_km
        candidates = []
        for row in rows:
            if not service_matches(row, filters):
                continue
            if filters.open_now and opening_status(row) not in {'open', 'closing'}:
                continue
            if named_ids and row.get('id_restaurante') not in named_ids:
                continue
            if location and location not in normalized(' '.join(str(row.get(k) or '') for k in ('distrito', 'direccion'))):
                continue
            text = normalized(' '.join(str(row.get(k) or '') for k in ('nombre', 'tipo_cocina', 'descripcion')))
            if cuisine and not (cuisine in text or (cuisine == 'marisc' and any(x in text for x in ('marin', 'cevicher', 'pescado'))) or (cuisine == 'chifa' and any(x in text for x in ('chin', 'oriental')))):
                continue
            distance = _distance_km(origin, row)
            candidates.append((row, distance))
        if origin:
            candidates.sort(key=lambda item: (item[1] is None, item[1] if item[1] is not None else float('inf'), -(money(item[0].get('calificacion')) or Decimal(0)), str(item[0].get('nombre') or '')))
        else:
            candidates.sort(key=lambda item: (-(money(item[0].get('calificacion')) or Decimal(0)), str(item[0].get('nombre') or '')))
        cards, lines = [], []
        for row, distance in candidates[:3]:
            status = opening_status(row)
            card = {'name': str(row.get('nombre') or '')[:120], 'district': str(row.get('distrito') or '')[:120], 'address': str(row.get('direccion') or '')[:200], 'cuisine': str(row.get('tipo_cocina') or '')[:100], 'price': None, 'distance_km': distance, 'url': f"/negocio/{int(row['id_restaurante'])}"}
            cards.append(card)
            hours = {'open': 'abierto según horario registrado', 'closing': 'cierra en menos de 30 minutos', 'closed': 'cerrado según horario registrado', 'unknown': 'horario no confirmado'}[status]
            promo = str(row.get('promocion_texto') or '')[:200] if 'promocion' in ' '.join(queries) or 'oferta' in ' '.join(queries) else ''
            lines.append(' · '.join(x for x in (card['name'], card['cuisine'], card['address'] or card['district'], f'{distance:.1f} km' if distance is not None else '', hours, promo) if x))
        reply = ('Restaurantes publicados que coinciden:\n' + '\n'.join(f'{i+1}. {line}' for i, line in enumerate(lines))) if cards else ('No encontré restaurantes publicados que coincidan con esos filtros.' if rows else 'Todavía no hay restaurantes publicados disponibles para recomendar en SmartResto.')
        if re.search(r'\b(cerca|cercano|cercana)\b', current) and origin is None:
            reply += '\nNo recibí tu ubicación: no puedo ordenarlos por cercanía. Permite la ubicación o indica un distrito.'
        elif origin and cards and all(card['distance_km'] is None for card in cards):
            reply += '\nEstos negocios no tienen coordenadas disponibles; no puedo calcular su distancia.'
        return {'success': True, 'reply': reply, 'restaurants': cards, 'source': 'public_catalog', 'filters': {'location': location, 'cuisine': cuisine, 'max_price': None}}
    # A budget means the price of an orderable dish, never the historical
    # average price of a whole restaurant.  Only this repository includes the
    # public/menu/stock checks required for a customer recommendation.
    try:
        dishes = PlatosRepository.list_recomendables()
    except Exception:
        from flask import current_app
        current_app.logger.exception('No se pudo consultar el catálogo de platos del Copilot')
        return {'success': False, 'error': 'No pude consultar los platos disponibles. Inténtalo nuevamente.'}
    requested_words = {word for word in re.findall(r"[a-z]{4,}", normalized(' '.join(queries)))
                       if word not in {'quiero', 'algo', 'menos', 'hasta', 'limite', 'cerca', 'soles', 'plato', 'comida', 'recomiendame'}}
    selected_dishes = []
    for dish in dishes:
        dish_text = normalized(' '.join(str(dish.get(key) or '') for key in ('nombre', 'descripcion', 'categoria')) + ' ' + ' '.join(dish.get('etiquetas') or []))
        if specific_intent:
            if 'huancaina' in current:
                if not re.search(r'\bpapa\b.*\bhuancaina\b', normalized(dish.get('nombre'))):
                    continue
            elif re.search(r'\bpollo\s+a\s+la\s+brasa\b', current):
                if not re.search(r'\bpollo\b.*\bbrasa\b', normalized(dish.get('nombre'))):
                    continue
            elif not re.search(r'\bpapas?\b', dish_text):
                continue
        if wants_light:
            words = set(re.findall(r'[a-z]+', normalized(' '.join(str(dish.get(k) or '') for k in ('nombre', 'descripcion', 'categoria')) + ' ' + ' '.join(dish.get('etiquetas') or []))))
            title = set(re.findall(r'[a-z]+', normalized(dish.get('nombre'))))
            if not (words & {'ligero', 'ligera', 'liviano', 'liviana'} or ('ensalada' in title and not title & {'frito', 'frita', 'broaster'})):
                continue
        restaurant = next((row for row in rows if row.get('id_restaurante') == dish.get('id_restaurante')), None)
        if not restaurant or not service_matches(restaurant, filters):
            continue
        if filters.open_now and opening_status(restaurant) not in {'open', 'closing'}:
            continue
        if not category_matches(dish, filters.category) or not compatible_diet(dish, filters):
            continue
        if named_ids and dish.get('id_restaurante') not in named_ids:
            continue
        address = normalized(' '.join(str((restaurant or {}).get(key) or '') for key in ('distrito', 'direccion')))
        if location and location not in address:
            continue
        if cuisine and not matches_cuisine(cuisine, dish, restaurant):
            continue
        price = money(dish.get('precio'))
        if ceiling is not None and (price is None or price > ceiling):
            continue
        if restaurant:
            score_text = normalized(' '.join(str(dish.get(key) or '') for key in ('nombre', 'descripcion', 'categoria', 'restaurante_nombre')))
            score = sum(word in score_text for word in requested_words)
            if 'liger' in normalized(' '.join(queries)) and any(word in score_text for word in ('ensalada', 'fresco', 'ligero', 'saludable')):
                score += 3
            from app.services.recommendations import _distance_km
            distance = _distance_km(origin, restaurant)
            selected_dishes.append((dish, restaurant, score, distance))
    if selected_dishes:
        selected_dishes.sort(key=lambda item: (-item[2], _accompaniment(item[0]) if not cuisine else False,
            item[3] is None if origin else False, item[3] if item[3] is not None else float('inf'),
            (money(item[0].get('precio')) or Decimal('999999')) if filters.cheaper or ceiling is None else -(money(item[0].get('precio')) or Decimal(0)),
            str(item[0].get('nombre') or '')))
        # Interleave restaurants within each relevance/meal tier, while still
        # allowing multiple dishes from the same restaurant in later rounds.
        if restaurant_request or re.search(r'\brestaurantes?\b', ' '.join(queries)):
            diversified = []
            remaining = list(selected_dishes)
            while remaining:
                seen = set()
                deferred = []
                first_tier = (remaining[0][2], _accompaniment(remaining[0][0]))
                for item in remaining:
                    tier = (item[2], _accompaniment(item[0]))
                    rid = item[1].get('id_restaurante')
                    if tier == first_tier and rid not in seen:
                        diversified.append(item)
                        seen.add(rid)
                    else:
                        deferred.append(item)
                remaining = deferred
            selected_dishes = diversified
        cards, lines = [], []
        for dish, row, _score, distance in selected_dishes:
            rid = row.get('id_restaurante')
            dish_price = money(dish.get('precio'))
            card = {'name': str(row.get('nombre') or 'Restaurante')[:120], 'district': str(row.get('distrito') or '')[:120],
                    'cuisine': str(row.get('tipo_cocina') or dish.get('categoria') or '')[:100],
                    'address': str(row.get('direccion') or '')[:200], 'distance_km': distance,
                    'price': str(dish_price) if dish_price is not None else None,
                    'dish': str(dish.get('nombre') or '')[:120], 'dish_price': str(dish_price) if dish_price is not None else None,
                    'rating': str(money(row.get('calificacion'))) if money(row.get('calificacion')) is not None else None,
                    'url': f"/negocio/{int(rid)}"}
            cards.append(card)
            address = f" · {card['address']}" if card['address'] else (f" · {card['district']}" if card['district'] else '')
            distance_text = f" · a {distance:.1f} km" if distance is not None else ''
            reason = ' · plato marino según sus datos' if cuisine == 'marisc' else (' · plato criollo' if cuisine == 'crioll' else '')
            status = opening_status(row)
            hours = {'open': 'abierto según horario registrado', 'closing': 'cierra pronto según horario registrado', 'closed': 'cerrado según horario registrado', 'unknown': 'horario no confirmado'}[status]
            lines.append(f"{card['name']}: {card['dish']} (S/ {card['dish_price']}){reason}{address}{distance_text} · {hours}")
            if len(cards) >= 6:
                break
        budget_note = f' de hasta S/ {ceiling}' if ceiling is not None else ''
        reply = f'Encontré {len(selected_dishes)} plato(s) disponible(s){budget_note}; muestro {len(cards)}:\n' + '\n'.join(f'{i + 1}. {line}.' for i, line in enumerate(lines))
        if cuisine:
            reply += '\nLa coincidencia corresponde al plato indicado; un restaurante puede ofrecer más de un tipo de cocina.'
        if filters.dietary or filters.allergens:
            reply += '\nLa coincidencia se basa en lo declarado en la carta; confirma ingredientes, alérgenos y contaminación cruzada directamente con el negocio.'
        if not cuisine and ceiling is None and not filters.category and not filters.dietary and not filters.allergens and not specific_intent and not wants_light:
            reply += '\n¿Prefieres alguna zona, tipo de comida o presupuesto?'
        if re.search(r'\b(cerca|cercano|cercana)\b', ' '.join(queries)) and origin is None:
            reply += '\nNo recibí tu ubicación; indícame un distrito o permite usarla para ordenar por cercanía.'
        return {'success': True, 'reply': reply, 'restaurants': cards, 'source': 'public_dish_catalog',
                'filters': {'location': location, 'cuisine': cuisine, 'max_price': str(ceiling) if ceiling is not None else None}}

    selected = []
    for row in rows if ceiling is None and not cuisine and not wants_light and not specific_intent and not filters.category and not filters.dietary and not filters.allergens and not filters.delivery and not filters.open_now else []:
        if named_ids and row.get('id_restaurante') not in named_ids:
            continue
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
                'address': str(row.get('direccion') or '')[:200],
                'price': str(price) if price is not None else None, 'rating': str(rating) if rating is not None else None,
                'url': f"/negocio/{int(row['id_restaurante'])}"}
        cards.append(card)
        details = [name, str(row.get('direccion') or ''), f'en {district}' if district else '', f'precio promedio de {price} soles' if price is not None else '']
        lines.append('. '.join(part for part in details if part))
    if cards:
        reply = 'Estas opciones están publicadas en SmartResto:\n' + '\n'.join(f'{i + 1}. {line}.' for i, line in enumerate(lines))
        reply += '\nPuedes abrir su carta. Los precios son promedios registrados; la publicación no confirma que estén abiertos ahora.'
    elif rows:
        reply = 'No encontré restaurantes publicados que coincidan con esos filtros. Puedes cambiar la zona, el tipo de cocina o el presupuesto.'
        if filters.dietary or filters.allergens:
            reply += ' No puedo confirmar que los demás platos sean seguros; consulta al negocio sobre ingredientes y contaminación cruzada.'
    else:
        reply = 'Todavía no hay restaurantes publicados disponibles para recomendar en SmartResto.'
    if re.search(r'\b(cerca|cercano|cercana)\b', ' '.join(queries)):
        reply += '\nNo pude calcular cercanía con los datos disponibles; indica un distrito y revisa la dirección del negocio.'
    return {'success': True, 'reply': reply, 'restaurants': cards, 'source': 'public_catalog',
            'filters': {'location': location, 'cuisine': cuisine, 'max_price': str(ceiling) if ceiling is not None else None}}
