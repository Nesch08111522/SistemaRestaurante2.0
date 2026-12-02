"""Public SmartScan: a photo is analysed in memory, then matched to real stock."""
from __future__ import annotations

import re
import unicodedata
from io import BytesIO
from PIL import Image, UnidentifiedImageError

from flask import Blueprint, jsonify, render_template, request, session

bp = Blueprint("smartscan", __name__, template_folder="../templates")
_MIMES = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}


def _image_type(data: bytes) -> str | None:
    try:
        with Image.open(BytesIO(data)) as image:
            mime = _MIMES.get(image.format)
            if not mime or image.width * image.height > 20_000_000:
                return None
            image.verify()
            return mime
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        return None


def _origin() -> tuple[float, float] | None:
    try:
        lat, lng = float(request.form["latitud"]), float(request.form["longitud"])
        return (lat, lng) if -90 <= lat <= 90 and -180 <= lng <= 180 else None
    except (KeyError, TypeError, ValueError):
        return None


def _tokens(value: object) -> set[str]:
    """Accent-insensitive terms used only to match records already in our catalogue."""
    normalized = unicodedata.normalize("NFKD", str(value or "").casefold())
    plain = "".join(char for char in normalized if not unicodedata.combining(char))
    return {term for term in re.findall(r"[a-z0-9]{3,}", plain) if term not in {"con", "para", "del", "las", "los", "una", "por"}}


def _match_score(name: str, row: dict) -> int:
    """Ground photo identification in dish metadata, favouring descriptions over names."""
    query = _tokens(name)
    if not query:
        return 0
    title = _tokens(row.get("nombre"))
    description = _tokens(row.get("descripcion"))
    category = _tokens(row.get("categoria"))
    tags = _tokens(" ".join(row.get("etiquetas") or []))
    # Description carries the richer culinary information; title is still a
    # useful exact signal. No outside image catalogue participates here.
    return len(query & description) * 5 + len(query & title) * 4 + len(query & tags) * 3 + len(query & category) * 2


@bp.route("/scan", methods=["GET", "POST"])
def scan():
    if request.method == "GET":
        return render_template("smartscan/index.html")
    photo = request.files.get("photo")
    if not photo or not photo.filename:
        return jsonify(success=False, error="Selecciona una fotografía del plato."), 400
    raw = photo.read(8 * 1024 * 1024 + 1)
    mime_type = _image_type(raw)
    if not raw or not mime_type:
        return jsonify(success=False, error="La imagen debe ser JPEG, PNG o WebP válido."), 400
    if len(raw) > 8 * 1024 * 1024:
        return jsonify(success=False, error="La imagen no puede superar 8 MB."), 413
    from app.ai.vision import analyze_dish_photo
    from app.repositories.platos import PlatosRepository
    draft = analyze_dish_photo(image_bytes=raw, mime_type=mime_type, id_usuario_actor=int(session.get("user_id") or 0))
    if not isinstance(draft, dict) or draft.get('simulado') or draft.get('degradado') or draft.get('mock'):
        return jsonify(success=False, error='El análisis de imagen no está disponible. Inténtalo nuevamente más tarde.'), 503
    name = str(draft.get("nombre_sugerido") or "").strip()
    if not name:
        return jsonify(success=False, error='No pudimos identificar el plato. Prueba otra fotografía más clara.'), 422
    rows = PlatosRepository.list_recomendables()
    needle = name.casefold()
    matches = []
    for source in rows:
        row = dict(source)
        score = _match_score(name, row)
        if needle and needle in str(row.get("nombre", "")).casefold():
            score += 12
        if score:
            row["coincidencia_score"] = score
            matches.append(row)
    matches.sort(key=lambda row: (-row["coincidencia_score"], row["nombre"].casefold()))
    origin = _origin()
    if origin:
        from app.services.recommendations import _distance_km
        for row in matches:
            row["distancia_km"] = _distance_km(origin, row)
        matches.sort(key=lambda row: (row["distancia_km"] is None, row["distancia_km"] or 0, -row["coincidencia_score"], row["nombre"].casefold()))
    matches = matches[:6]
    user_id = int(session.get("user_id") or 0)
    if user_id and name:
        from app.models.search_history import SearchHistoryModel
        SearchHistoryModel.register_search(user_id, termino=name[:240], consulta="SmartScan: " + name[:228])
    role = str((session.get("user") or {}).get("role") or "")
    owner_mode = role in {"business_owner", "business_admin", "manager"}
    html = render_template("smartscan/_result.html", draft=draft, matches=matches, owner_mode=owner_mode)
    return jsonify(success=True, html=html, total_catalogo=len(rows), total_coincidencias=len(matches)), 200
