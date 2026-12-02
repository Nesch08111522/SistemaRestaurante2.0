"""Public discovery and recommendations grounded in the live catalogue."""
from __future__ import annotations

from decimal import Decimal, InvalidOperation

from flask import Blueprint, jsonify, render_template, request, url_for

from app.core.auth_guard import login_required
from app.models.restaurant import RestaurantModel

bp = Blueprint("discovery", __name__, template_folder="../../templates/discovery")


@bp.get("/")
def index():
    return render_template("discovery/index.html")


@bp.get("/api/restaurants")
def api_restaurants():
    from app.repositories.platos import PlatosRepository
    from app.services.catalog_filters import filter_dishes, plain
    q = (request.args.get("q") or "").strip()
    candidatos = RestaurantModel.list_published(limit=None)
    dishes_available = True
    try:
        platos = PlatosRepository.list_recomendables()
    except Exception:
        # A public text search must still return published restaurants when a
        # menu/stock relation is temporarily unavailable.  It never fabricates
        # dish matches in this degraded mode.
        if any(request.args.get(key) for key in ('min_price', 'max_price', 'plato_categoria', 'tipo_comida', 'dieta', 'alergeno_modo')):
            return jsonify(error='No se pudo consultar el catálogo de platos. Inténtalo nuevamente.'), 503
        dishes_available = False
        platos = []
    import re
    ignored = {'comida', 'comidas', 'restaurante', 'restaurantes', 'plato', 'platos', 'de', 'la', 'el', 'con', 'un', 'una', 'busco', 'quiero', 'recomienda'}
    query_words = {word for word in re.findall(r'\w+', plain(q)) if len(word) > 1 and word not in ignored}
    def matches_words(text):
        words = re.findall(r'\w+', plain(text))
        return bool(query_words) and all(any(word == candidate or (len(word) >= 5 and candidate.startswith(word[:5])) for candidate in words) for word in query_words)
    def dish_matches(plato):
        if not query_words:
            return False
        text = " ".join(str(plato.get(key) or "") for key in ("nombre", "descripcion", "categoria", "restaurante_nombre"))
        text += " " + " ".join(str(tag) for tag in (plato.get("etiquetas") or []))
        return matches_words(text)
    dish_filters = dict(minimum=request.args.get('min_price'), maximum=request.args.get('max_price'),
                        category=request.args.get('plato_categoria', '').strip(), cuisine=request.args.get('tipo_comida', '').strip(),
                        dietary=request.args.get('dieta', '').strip(), allergen=request.args.get('alergeno', '').strip(),
                        allergen_mode=request.args.get('alergeno_modo', '').strip())
    has_dish_filters = any(value not in (None, '') for value in dish_filters.values())
    try:
        filtered_dishes = filter_dishes(platos, **dish_filters)
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    platos_encontrados = [p for p in filtered_dishes if dish_matches(p)] if q else (filtered_dishes if has_dish_filters else [])
    restaurant_ids_por_plato = {p.get("id_restaurante") for p in platos_encontrados}
    if q and query_words:
        candidatos = [r for r in candidatos if matches_words(' '.join(str(r.get(key) or '') for key in ('nombre', 'descripcion', 'tipo_cocina'))) or r.get("id_restaurante") in restaurant_ids_por_plato]
    if has_dish_filters:
        ids = {p.get('id_restaurante') for p in filtered_dishes}
        candidatos = [r for r in candidatos if r.get('id_restaurante') in ids]
    categoria = request.args.get("categoria")
    if categoria:
        try:
            candidatos = [r for r in candidatos if r.get("id_categoria") == int(categoria)]
        except ValueError:
            pass
    if request.args.get("solo_verificados", "").lower() in {"1", "true", "yes", "on"}:
        candidatos = [r for r in candidatos if r.get("verificado") is True]
    distrito = (request.args.get("distrito") or "").strip().casefold()
    if distrito:
        candidatos = [r for r in candidatos if (r.get("distrito") or "").casefold() == distrito]
    allowed_restaurants = {r.get('id_restaurante') for r in candidatos}
    platos_encontrados = [p for p in platos_encontrados if p.get('id_restaurante') in allowed_restaurants]
    dish_payload = [{"id_plato": p.get("id_plato"), "nombre": p.get("nombre"), "descripcion": p.get("descripcion"), "categoria": p.get("categoria"), "precio": p.get("precio"), "restaurante": p.get("restaurante_nombre"), "id_restaurante": p.get("id_restaurante")} for p in platos_encontrados[:24]]
    return jsonify(total=len(candidatos), restaurantes=candidatos, platos=dish_payload, catalogo_platos_disponible=dishes_available), 200


@bp.get("/api/map")
def api_map():
    points = [{"id": r.get("id_restaurante"), "nombre": r.get("nombre"), "lat": float(r["latitud"]), "lng": float(r["longitud"]), "categoria": r.get("id_categoria"), "calificacion": float(r["calificacion"]) if r.get("calificacion") is not None else None, "url": f"/negocio/{r.get('id_restaurante')}"} for r in RestaurantModel.list_published(limit=None) if r.get("latitud") is not None and r.get("longitud") is not None]
    return jsonify(total=len(points), puntos=points), 200


@bp.get('/api/dishes')
def api_dishes():
    from app.repositories.platos import PlatosRepository
    from app.services.catalog_filters import filter_dishes
    try:
        rows = filter_dishes(PlatosRepository.list_recomendables(), minimum=request.args.get('min_price'),
            maximum=request.args.get('max_price'), category=request.args.get('plato_categoria', '').strip(),
            cuisine=request.args.get('tipo_comida', '').strip(), dietary=request.args.get('dieta', '').strip(),
            allergen=request.args.get('alergeno', '').strip(), allergen_mode=request.args.get('alergeno_modo', '').strip())
    except ValueError as exc:
        return jsonify(success=False, error=str(exc)), 400
    return jsonify(success=True, total=len(rows), platos=[{'id_plato': p['id_plato'], 'id_restaurante': p['id_restaurante']} for p in rows]), 200


@bp.post("/api/ai/interpret")
def api_ai_interpret():
    from flask import session
    from app.services.natural_search import interpret
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or not isinstance(payload.get("query"), str):
        return jsonify(success=False, error="Envía una consulta de texto."), 400
    query = payload["query"].strip()
    if not query or len(query) > 300:
        return jsonify(success=False, error="La consulta debe tener entre 1 y 300 caracteres."), 400
    return jsonify(success=True, interpretacion=interpret(query, id_usuario_actor=int(session.get("user_id") or 0))), 200


@bp.post("/api/recommend")
def api_recommend():
    from flask import session
    from app.ai.recommender import recommend
    from app.models.search_history import SearchHistoryModel
    from app.repositories.favoritos import FavoritosRepository
    from app.repositories.feedback_recomendaciones_usuario import FeedbackRecomendacionesUsuarioRepository
    from app.repositories.platos import PlatosRepository
    from app.repositories.usuarios import UsuariosPreferenciasRepository, UsuariosRestriccionesRepository
    from app.services.catalog_filters import filter_dishes
    from app.services.copilot_context import Filters, compatible_diet, opening_status, service_matches, interpret_filters
    payload = request.get_json(silent=True)
    if payload is None: payload = {}
    if not isinstance(payload, dict): return jsonify(success=False, error="Envía una consulta de IA en formato JSON."), 400
    restricciones = payload.get("restricciones", payload.get("restrictions", [])) or []
    preferencias = payload.get("preferencias", payload.get("preferences", [])) or []
    if not isinstance(restricciones, list) or not isinstance(preferencias, list) or not all(isinstance(x, str) for x in [*restricciones, *preferencias]):
        return jsonify(success=False, error="preferencias y restricciones deben ser listas de texto."), 400
    contexto = payload.get("contexto", payload.get("query", payload.get("goal", ""))) or "busco algo rico cerca de mí"
    if not isinstance(contexto, str): return jsonify(success=False, error="La consulta debe ser texto."), 400
    detected = interpret_filters([contexto])
    allergens = payload.get('alergenos', [])
    if not isinstance(allergens, list) or any(not isinstance(x, str) or len(x) > 60 for x in allergens) or len(allergens) > 16:
        return jsonify(success=False, error='Alérgenos inválidos.'), 400
    uid = int(session.get("user_id") or 0)
    if uid:
        preferencias = list(dict.fromkeys([*UsuariosPreferenciasRepository.list_for_user(uid), *preferencias])); restricciones = list(dict.fromkeys([*UsuariosRestriccionesRepository.list_for_user(uid), *restricciones]))
        history = SearchHistoryModel.get_full(uid)["busquedas"]; terms = [x.get("termino", "") for x in history]; favorites = {x["id_restaurante"] for x in FavoritosRepository.list_by_usuario(uid)}
        from psycopg.errors import UndefinedTable
        try:
            feedback = FeedbackRecomendacionesUsuarioRepository.list_for_user(uid)
        except UndefinedTable:
            feedback = {}
    else: terms, favorites, feedback = [], set(), {}
    location = payload.get("ubicacion") or ({"latitud": payload["lat"], "longitud": payload["lng"]} if "lat" in payload and "lng" in payload else None)
    origin = None
    if location is not None:
        try:
            origin = float(location["latitud"]), float(location["longitud"])
            if not (-90 <= origin[0] <= 90 and -180 <= origin[1] <= 180): raise ValueError
        except (KeyError, TypeError, ValueError): return jsonify(success=False, error="Ubicación inválida."), 400
    max_price = payload.get("max_price")
    if max_price is not None:
        try:
            price = Decimal(str(max_price))
            if not price.is_finite() or price < 0: raise InvalidOperation
        except (InvalidOperation, ValueError): return jsonify(success=False, error="max_price es inválido."), 400
    # Enforce an explicit budget in the request text even when a legacy client
    # did not call the interpreter or did not forward its result.
    from app.services.natural_search import extract_deterministic
    extracted_budget = extract_deterministic(contexto)['max_price']
    textual_budget = Decimal(str(extracted_budget)) if extracted_budget is not None else None
    if textual_budget is not None:
        max_price = min(Decimal(str(max_price)), textual_budget) if max_price is not None else textual_budget
    selected_filters = payload.get('filters') or {}
    filter_keys = {'min_price', 'max_price', 'plato_categoria', 'tipo_comida', 'dieta', 'alergeno', 'alergeno_modo'}
    if not isinstance(selected_filters, dict) or set(selected_filters) - filter_keys or any(not isinstance(value, (str, int, float)) or isinstance(value, bool) for value in selected_filters.values()):
        return jsonify(success=False, error='Filtros de platos inválidos.'), 400
    try:
        source = filter_dishes(PlatosRepository.list_recomendables(), minimum=selected_filters.get('min_price'),
            maximum=selected_filters.get('max_price'), category=selected_filters.get('plato_categoria', ''),
            cuisine=selected_filters.get('tipo_comida', ''), dietary=selected_filters.get('dieta', ''),
            allergen=selected_filters.get('alergeno', ''), allergen_mode=selected_filters.get('alergeno_modo', ''))
    except ValueError as exc:
        return jsonify(success=False, error=str(exc)), 400
    dietary_context = Filters(dietary=set(restricciones) | detected.dietary, allergens={term[4:] for term in restricciones if term.startswith('sin ')} | detected.allergens | set(allergens))
    source = [p for p in source if compatible_diet(p, dietary_context)]
    for key in ('delivery', 'abierto_ahora'):
        if key in payload and not isinstance(payload[key], bool):
            return jsonify(success=False, error='Filtro de servicio inválido.'), 400
    service_filters = Filters(delivery=payload.get('delivery', False) or detected.delivery)
    source = [p for p in source if service_matches(p, service_filters) and (not (payload.get('abierto_ahora') or detected.open_now) or opening_status(p) in {'open', 'closing'})]
    catalog = [{"id": p["id_plato"], "tipo": "plato", "nombre": p["nombre"], "descripcion": p.get("descripcion"), "restaurante": p["restaurante_nombre"], "restaurante_cocina": p.get("restaurante_cocina"), "id_restaurante": p["id_restaurante"], "precio": float(p.get("precio") or 0), "restricciones": p.get("restricciones_dieteticas") or [], "etiquetas": p.get("etiquetas") or [], "categoria": p.get("categoria"), "calificacion": p.get("calificacion"), "latitud": p.get("latitud"), "longitud": p.get("longitud"), "promocion": bool(p.get("promocion")), "foto_url": url_for('ar.public_asset', resource_id=p['foto_recurso'], kind='foto') if p.get('foto_recurso') else None} for p in source]
    result = recommend(id_usuario_actor=uid, restricciones=restricciones, preferencias=preferencias, catalogo=catalog, contexto=contexto[:300], max_price=max_price, favorite_restaurant_ids=favorites, search_terms=terms, origin=origin, feedback_by_dish=feedback)
    if uid and contexto.strip(): SearchHistoryModel.register_search(uid, termino=contexto.strip()[:240], consulta=contexto.strip()[:240])
    return jsonify(success=True, catalogo_total=len(catalog), recomendacion=result), 200


@bp.post("/api/recommend/feedback")
@login_required
def api_recommend_feedback():
    from flask import session
    from app.repositories.feedback_recomendaciones_usuario import FeedbackRecomendacionesUsuarioRepository
    from app.repositories.platos import PlatosRepository
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict): return jsonify(success=False, error="Envía id_plato y valor."), 400
    try: dish_id = int(payload.get("id_plato"))
    except (TypeError, ValueError): return jsonify(success=False, error="id_plato es obligatorio."), 400
    if payload.get("valor") not in {"me_interesa", "no_me_interesa"}: return jsonify(success=False, error="valor debe ser me_interesa o no_me_interesa."), 400
    if not PlatosRepository.get_by_id(dish_id): return jsonify(success=False, error="Plato no encontrado."), 404
    row = FeedbackRecomendacionesUsuarioRepository.upsert(id_usuario=int(session["user_id"]), id_plato=dish_id, valor=payload["valor"])
    return jsonify(success=True, feedback=row), 200
