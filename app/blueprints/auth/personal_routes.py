"""Private history and reviews, restricted to the active account."""
from flask import jsonify, render_template, request, redirect, url_for, flash
from app.core.auth_guard import login_required
from app.models.review import ReviewModel
from app.models.restaurant import RestaurantModel
from app.models.search_history import SearchHistoryModel
from app.services.personal import save_review
from app.blueprints.workspace import actor, body, positive_id, text, workspace_errors
from . import bp


@bp.get('/history')
@workspace_errors
@login_required
def history():
    return render_template('workspace/history.html', history=SearchHistoryModel.get_full(actor()['id']))


@bp.get('/reviews')
@workspace_errors
@login_required
def reviews():
    from app.repositories.resena_seguimiento import ReviewTracking
    own = ReviewModel.list_by_usuario(actor()['id'], limit=100)
    states = ReviewTracking.own_states(actor()['id']) if own and ReviewTracking.available() else {}
    rows = []
    for review in own:
        restaurant = RestaurantModel.get_by_id(review['id_restaurante'], full=False)
        rows.append({**review, 'restaurant': restaurant, 'moderacion': states.get(review['id_resena'])})
    return render_template('workspace/reviews.html', reviews=rows,
                           restaurants=RestaurantModel.list_published(limit=100))


@bp.put('/api/reviews')
@workspace_errors
@login_required
def save_my_review():
    data = body({'restaurant_id', 'rating', 'comment'})
    restaurant_id = positive_id(data.get('restaurant_id'))
    rating = data.get('rating')
    if type(rating) is not int or not 1 <= rating <= 5:
        from app.blueprints.workspace import WorkspaceError
        raise WorkspaceError('La calificación debe estar entre 1 y 5.')
    comment = text(data.get('comment', ''), 'el comentario', 1000)
    review = save_review(user_id=actor()['id'], restaurant_id=restaurant_id,
                         rating=rating, comment=comment)
    return jsonify(success=True, review=review)


@bp.post('/reviews/<int:review_id>/apelar')
@workspace_errors
@login_required
def appeal_review(review_id):
    from app.repositories.resena_seguimiento import ReviewTracking
    from app.blueprints.workspace import WorkspaceError
    detail = ' '.join(request.form.get('detail', '').split())
    if not 10 <= len(detail) <= 1000:
        raise WorkspaceError('Explica tu apelación en entre 10 y 1000 caracteres.')
    try:
        found = ReviewTracking.action(review_id, actor()['id'], 'apelar', 'revision_autor', detail, author_only=True)
    except ValueError as exc:
        raise WorkspaceError(str(exc), 409) from exc
    if not found:
        raise WorkspaceError('Reseña no encontrada.', 404)
    flash('Apelación registrada para revisión.', 'success')
    return redirect(url_for('auth.reviews'))


@bp.post('/reviews/<int:review_id>/reportar')
@workspace_errors
@login_required
def report_review(review_id):
    from app.repositories.resena_seguimiento import ReviewTracking
    from app.blueprints.workspace import WorkspaceError
    detail = ' '.join(request.form.get('detail', '').split())
    if not 10 <= len(detail) <= 1000:
        raise WorkspaceError('Explica el reporte en entre 10 y 1000 caracteres.')
    if not ReviewTracking.action(review_id, actor()['id'], 'reportar', 'reporte_usuario', detail):
        raise WorkspaceError('Reseña no encontrada.', 404)
    flash('Reporte registrado; una persona deberá revisarlo.', 'success')
    return redirect(request.referrer if request.referrer and request.referrer.startswith(request.host_url) else url_for('public.home'))
