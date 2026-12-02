"""Private restaurant correction conversations using existing moderation storage."""
from flask import render_template, request, redirect, url_for, flash
from app.core.auth_guard import login_required
from app.blueprints.workspace import actor, WorkspaceError, workspace_errors
from app.db.repository import shared_transaction
from app.repositories.restaurantes import RestaurantesRepository
from app.repositories.moderaciones import ModeracionesRepository
from app.repositories.notificaciones import NotificacionesRepository
from app.repositories.usuarios import UsuariosRepository
from app.repositories.auditoria import EventosAuditoriaRepository
from . import bp

MESSAGE_TYPE = 'restaurante_mensaje'

@bp.route('/moderaciones/<int:restaurant_id>/mensajes', methods=['GET', 'POST'])
@workspace_errors
@login_required
def moderation_messages(restaurant_id):
    user = actor()
    restaurant = RestaurantesRepository.get_by_id(restaurant_id)
    is_admin = user.get('role') == 'admin'
    if not restaurant or (not is_admin and restaurant.get('id_propietario') != user['id']):
        raise WorkspaceError('Conversación no encontrada.', 404)
    owner_id = restaurant.get('id_propietario')
    if not owner_id:
        raise WorkspaceError('El restaurante no tiene un propietario asignado para recibir mensajes.', 409)
    if request.method == 'POST':
        message = request.form.get('message', '').strip()
        if not message or len(message) > 2000:
            raise WorkspaceError('Escribe un mensaje de entre 1 y 2000 caracteres.', 400)
        link = url_for('admin.moderation_messages', restaurant_id=restaurant_id)
        with shared_transaction():
            ModeracionesRepository.insert(tipo_contenido=MESSAGE_TYPE, id_contenido=restaurant_id,
                id_usuario=user['id'], motivo=message,
                id_decisor_humano=user['id'] if is_admin else None)
            recipients = [owner_id] if is_admin else [row['id_usuario'] for row in UsuariosRepository.list_by_role('admin', limit=1000)]
            NotificacionesRepository.insert_many(ids_usuarios=list(set(recipients) - {user['id']}),
                tipo='moderacion_mensaje',
                titulo=('Corrección solicitada: ' if is_admin else 'Respuesta del empresario: ') + restaurant['nombre'],
                mensaje=message, enlace=link)
            EventosAuditoriaRepository.record(accion='restaurante.mensaje_moderacion', tipo_recurso='restaurante',
                id_usuario_actor=user['id'], id_empresa=restaurant.get('id_empresa'),
                id_recurso=str(restaurant_id), id_solicitud=getattr(request, 'request_id', None))
        flash('Mensaje enviado. El destinatario recibirá una notificación en su cuenta.', 'success')
        return redirect(link)
    messages = ModeracionesRepository.list_by_contenido(MESSAGE_TYPE, restaurant_id)
    messages.sort(key=lambda row: row['id_moderacion'])
    return render_template('admin/moderation_messages.html', restaurant=restaurant,
                           messages=messages, is_admin=is_admin)
