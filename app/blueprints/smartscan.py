"""Public SmartScan: a photo is analysed in memory, then matched to real stock."""
from __future__ import annotations

from flask import Blueprint, jsonify, render_template, request, session

bp = Blueprint("smartscan", __name__, template_folder="../templates")
_MIMES = {b"\xff\xd8\xff": "image/jpeg", b"\x89PNG\r\n\x1a\n": "image/png", b"RIFF": "image/webp"}


def _image_type(data: bytes) -> str | None:
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return "image/webp"
    return next((mime for signature, mime in _MIMES.items() if data.startswith(signature)), None)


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
    name = str(draft.get("nombre_sugerido") or "").strip()
    rows = PlatosRepository.list_recomendables()
    needle = name.casefold()
    matches = [row for row in rows if needle and (needle in str(row.get("nombre", "")).casefold() or any(token in str(row.get("nombre", "")).casefold() for token in needle.split() if len(token) > 3))][:6]
    html = render_template("smartscan/_result.html", draft=draft, matches=matches)
    return jsonify(success=True, html=html, total_catalogo=len(rows), total_coincidencias=len(matches)), 200
