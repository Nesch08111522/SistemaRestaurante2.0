"""Admin-only review moderation; visibility is separate from blockchain anchors."""
from flask import render_template, request, redirect, url_for, flash
from app.core.auth_guard import login_required, role_required
from app.blueprints.workspace import actor, workspace_errors, WorkspaceError
from app.repositories.resena_seguimiento import ReviewTracking
from . import bp

REASONS = {'amenaza': 'Amenazas o acoso', 'datos_personales': 'Datos personales', 'spam': 'Spam o publicidad',
           'contenido_ilegal': 'Contenido ilegal', 'ajena': 'Contenido ajeno a la experiencia', 'otro': 'Otro motivo verificable'}


@bp.get('/resenas')
@workspace_errors
@login_required
@role_required('admin')
def review_tracking():
    import os
    mode = os.getenv('ANCHOR_MODE', 'off').strip().lower()
    automatic = os.getenv('ANCHOR_AUTO_ENABLED', 'true').strip().lower() in {'1', 'true', 'yes', 'on'}
    worker_message = ('Modo blockchain configurado. El procesamiento web automático está habilitado; el estado no verifica que el trabajador esté activo.' if mode == 'onchain' and automatic else
                      'Modo blockchain configurado; el procesamiento web automático está desactivado. Se requiere un trabajador externo supervisado.' if mode == 'onchain' else
                      'El envío automático a blockchain no está configurado. Las huellas pendientes aún no están confirmadas en la red.')
    if not ReviewTracking.available():
        return render_template('admin/review_tracking.html', available=False, reviews=[], worker_message=worker_message)
    return render_template('admin/review_tracking.html', available=True, reviews=ReviewTracking.list_admin(), worker_message=worker_message)


@bp.get('/resenas/<int:review_id>')
@workspace_errors
@login_required
@role_required('admin')
def review_detail(review_id):
    review = ReviewTracking.detail(review_id)
    if not review:
        raise WorkspaceError('Reseña no encontrada.', 404)
    from app.services.traceability import review_hash, moderation_hash
    import hmac
    integrity = 'no_disponible'
    try:
        if review.get('hash_canonico'):
            integrity = 'coincide' if hmac.compare_digest(review_hash(review), review['hash_canonico'].strip()) else 'difiere'
    except (RuntimeError, KeyError, TypeError, ValueError):
        pass
    events = ReviewTracking.history(review_id)
    for event in events:
        event['integrity'] = 'no_disponible'
        try:
            if event.get('ancla_hash'):
                event['integrity'] = 'coincide' if hmac.compare_digest(moderation_hash(event), event['ancla_hash'].strip()) else 'difiere'
        except (RuntimeError, KeyError, TypeError, ValueError):
            pass
    return render_template('admin/review_detail.html', review=review, events=events, anchors=ReviewTracking.anchors(review_id), versions=ReviewTracking.versions(review_id), reasons=REASONS, integrity=integrity)


@bp.post('/resenas/<int:review_id>/moderar')
@workspace_errors
@login_required
@role_required('admin')
def moderate_review(review_id):
    action = request.form.get('action')
    reason = request.form.get('reason', '')
    detail = ' '.join(request.form.get('detail', '').split())
    if action not in ('ocultar', 'restaurar') or request.form.get('confirm') != 'yes':
        raise WorkspaceError('Confirma explícitamente la decisión.')
    if (action == 'ocultar' and reason not in REASONS) or len(detail) < 10 or len(detail) > 1000:
        raise WorkspaceError('Selecciona un motivo y explica la decisión (10 a 1000 caracteres).')
    if action == 'restaurar':
        reason = 'restauracion'
    try:
        found = ReviewTracking.action(review_id, actor()['id'], action, reason, detail)
    except ValueError as exc:
        raise WorkspaceError(str(exc), 409) from exc
    if not found:
        raise WorkspaceError('Reseña no encontrada.', 404)
    flash('Decisión registrada. La huella de la reseña permanece sin cambios.', 'success')
    return redirect(url_for('admin.review_detail', review_id=review_id))
