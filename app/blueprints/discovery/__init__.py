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
    q = (request.args.get("q") or "").strip()
    candidatos = RestaurantModel.list_published(limit=None)
    try:
        platos = PlatosRepository.list_recomendables()
    except Exception:
        # A public text search must still return published restaurants when a
        # menu/stock relation is temporarily unavailable.  It never fabricates
        # dish matches in this degraded mode.
        platos = []
    query_words = {word for word in q.casefold().replace("/", " ").split() if len(word) > 1}
    def dish_matches(plato):
        if not query_words:
            return False
        text = " ".join(str(plato.get(key) or "") for key in ("nombre", "descripcion", "categoria", "restaurante_nombre"))
        text += " " + " ".join(str(tag) for tag in (plato.get("etiquetas") or []))
        folded = text.casefold()
        return all(word in folded for word in query_words) or any(word in folded for word in query_words)
    platos_encontrados = [p for p in platos if dish_matches(p)]
    restaurant_ids_por_plato = {p.get("id_restaurante") for p in platos_encontrados}
    if q:
        q = q.casefold()
        candidatos = [r for r in candidatos if q in (r.get("nombre") or "").casefold() or q in (r.get("descripcion") or "").casefold() or r.get("id_restaurante") in restaurant_ids_por_plato]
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
    if request.args.get("max_price"):
        try:
            maximum = Decimal(request.args["max_price"])
            if not maximum.is_finite() or maximum < 0: raise InvalidOperation
        except InvalidOperation:
            return jsonify(error="Precio máximo inválido"), 400
        permitted_ids = {p.get("id_restaurante") for p in platos if p.get("precio") is not None and Decimal(str(p["precio"])) <= maximum}
        candidatos = [r for r in candidatos if r.get("id_restaurante") in permitted_ids]
        platos_encontrados = [p for p in platos_encontrados if p.get("precio") is not None and Decimal(str(p["precio"])) <= maximum]
    dish_payload = [{"id_plato": p.get("id_plato"), "nombre": p.get("nombre"), "descripcion": p.get("descripcion"), "categoria": p.get("categoria"), "precio": p.get("precio"), "restaurante": p.get("restaurante_nombre"), "id_restaurante": p.get("id_restaurante")} for p in platos_encontrados[:24]]
    return jsonify(total=len(candidatos), restaurantes=candidatos, platos=dish_payload), 200


@bp.get("/api/map")
def api_map():
    points = [{"id": r.get("id_restaurante"), "nombre": r.get("nombre"), "lat": float(r["latitud"]), "lng": float(r["longitud"]), "categoria": r.get("id_categoria"), "calificacion": float(r["calificacion"]) if r.get("calificacion") is not None else None, "url": f"/negocio/{r.get('id_restaurante')}"} for r in RestaurantModel.list_published(limit=None) if r.get("latitud") is not None and r.get("longitud") is not None]
    return jsonify(total=len(points), puntos=points), 200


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
    payload = request.get_json(silent=True)
    if payload is None: payload = {}
    if not isinstance(payload, dict): return jsonify(success=False, error="Envía una consulta de IA en formato JSON."), 400
    restricciones = payload.get("restricciones", payload.get("restrictions", [])) or []
    preferencias = payload.get("preferencias", payload.get("preferences", [])) or []
    if not isinstance(restricciones, list) or not isinstance(preferencias, list) or not all(isinstance(x, str) for x in [*restricciones, *preferencias]):
        return jsonify(success=False, error="preferencias y restricciones deben ser listas de texto."), 400
    contexto = payload.get("contexto", payload.get("query", payload.get("goal", ""))) or "busco algo rico cerca de mí"
    if not isinstance(contexto, str): return jsonify(success=False, error="La consulta debe ser texto."), 400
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
    catalog = [{"id": p["id_plato"], "tipo": "plato", "nombre": p["nombre"], "descripcion": p.get("descripcion"), "restaurante": p["restaurante_nombre"], "id_restaurante": p["id_restaurante"], "precio": float(p.get("precio") or 0), "restricciones": p.get("restricciones_dieteticas") or [], "etiquetas": p.get("etiquetas") or [], "categoria": p.get("categoria"), "calificacion": p.get("calificacion"), "latitud": p.get("latitud"), "longitud": p.get("longitud"), "promocion": bool(p.get("promocion")), "foto_url": url_for('ar.public_asset', resource_id=p['foto_recurso'], kind='foto') if p.get('foto_recurso') else None} for p in PlatosRepository.list_recomendables()]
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
