# app/blueprints/admin/__init__.py
"""Blueprint del panel de administración de plataforma."""
from __future__ import annotations

from flask import Blueprint, jsonify, render_template, redirect, url_for, request, flash

from app.core.auth_guard import login_required, role_required
from app.repositories.empresas import EmpresasRepository
from app.repositories.usuarios import UsuariosRepository
from app.repositories.restaurantes import RestaurantesRepository
from app.blueprints.workspace import actor, workspace_errors, WorkspaceError
from app.db.repository import shared_transaction
from app.services.restaurant_name_moderation import analyze_restaurant_name

bp = Blueprint("admin", __name__, template_folder="../../templates/admin")


@bp.get("/")
@login_required
@role_required("admin")
def dashboard():
    empresas = EmpresasRepository.list_all(limit=200)
    usuarios = UsuariosRepository.list_by_role("admin", limit=200)
    return render_template(
        "admin/dashboard.html",
        total_empresas=len(empresas),
        empresas=empresas[:10],
        total_admins=len(usuarios),
    )


@bp.get("/api/stats")
@login_required
@role_required("admin")
def api_stats():
    empresas = EmpresasRepository.list_all(limit=1000)
    estados = {}
    for e in empresas:
        estados[e["estado"]] = estados.get(e["estado"], 0) + 1
    return jsonify({
        "total_empresas": len(empresas),
        "empresas_por_estado": estados,
    }), 200


@bp.get("/api/smartscan/insights")
@login_required
@role_required("admin")
def smartscan_insights():
    """Platform health counts for SmartScan; intentionally excludes images and prompts."""
    from app.repositories.decisiones_ia import DecisionesIARepository
    return jsonify({"metricas": DecisionesIARepository.summary_by_type(types=("dish_from_photo",))}), 200


@bp.get("/smartscan/escanear")
@login_required
@role_required("admin")
def smartscan_scanner():
    return render_template("smartscan/index.html", workspace_scan=True)


@bp.get("/smartscan")
@workspace_errors
@login_required
@role_required("admin")
def smartscan_dashboard():
    """Explainable, aggregate-only SmartScan operational view for administrators."""
    from app.repositories.decisiones_ia import DecisionesIARepository
    return render_template("admin/smartscan.html", metricas=DecisionesIARepository.summary_by_type(types=("dish_from_photo",)))


@bp.get('/moderaciones')
@workspace_errors
@login_required
@role_required('admin')
def moderations():
    restaurants = [{**row, 'name_review': analyze_restaurant_name(row.get('nombre'))}
                   for row in RestaurantesRepository.list_pending_review()]
    restaurants.sort(key=lambda row: not row['name_review']['flagged'])
    return render_template('admin/moderations.html', restaurants=restaurants,
                           flagged_count=sum(row['name_review']['flagged'] for row in restaurants))


@bp.post('/moderaciones/<int:restaurant_id>/aprobar')
@workspace_errors
@login_required
@role_required('admin')
def approve_restaurant(restaurant_id):
    from app.repositories.auditoria import EventosAuditoriaRepository
    with shared_transaction():
        restaurant = RestaurantesRepository.approve_and_publish(restaurant_id)
        if not restaurant:
            raise WorkspaceError('El restaurante no está pendiente o está bloqueado; actualiza la lista.', 409)
        review = analyze_restaurant_name(restaurant.get('nombre'))
        if review.get('blocked'):
            raise WorkspaceError('El nombre contiene referencias no permitidas a drogas o contenido sexual. Solicita su corrección antes de publicar.', 409)
        if review['flagged'] and request.form.get('name_review_confirmed') != 'yes':
            # Raising inside the transaction rolls back publication as well.
            raise WorkspaceError('Revisa la alerta del nombre y confirma la revisión antes de publicar.', 409)
        EventosAuditoriaRepository.record(accion='restaurante.aprobar_publicar', tipo_recurso='restaurante',
            id_usuario_actor=actor()['id'], id_empresa=restaurant.get('id_empresa'),
            id_recurso=str(restaurant_id), id_solicitud=getattr(request, 'request_id', None))
    flash('Restaurante aprobado y publicado.', 'success')
    return redirect(url_for('admin.moderations'))

from . import moderation_messages  # noqa: E402,F401

from . import restaurant_audit  # noqa: E402,F401
from . import review_tracking  # noqa: E402,F401
