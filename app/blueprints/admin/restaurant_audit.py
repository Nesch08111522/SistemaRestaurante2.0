"""Administrator-only, read-only restaurant review dossier."""
from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit
from flask import render_template
from app.core.auth_guard import login_required, role_required
from app.blueprints.workspace import WorkspaceError, workspace_errors
from app.repositories.restaurantes import RestaurantesRepository, RestaurantesEtiquetasRepository, RestaurantesCaracteristicasRepository, RestaurantesRestriccionesDieteticasRepository, RestaurantesCanalesMercadoRepository
from app.repositories.empresas import EmpresasRepository
from app.repositories.usuarios import UsuariosRepository
from app.repositories.platos import PlatosRepository
from app.repositories.moderaciones import ModeracionesRepository
from app.repositories.auditoria import EventosAuditoriaRepository
from app.services.restaurant_name_moderation import analyze_restaurant_name
from . import bp

def valid_number(value, minimum, maximum=None):
    try:
        number = Decimal(str(value))
        return number.is_finite() and number >= minimum and (maximum is None or number <= maximum)
    except (InvalidOperation, ValueError, TypeError):
        return False

def safe_image_url(value):
    value = str(value or '').strip()
    if any(ord(c) < 32 for c in value) or '\\' in value:
        return None
    if value.startswith('/static/'):
        return value
    try:
        parsed = urlsplit(value)
        if parsed.scheme in {'http', 'https'} and parsed.hostname and not parsed.username and not parsed.password:
            return value
    except ValueError:
        pass
    return None

def audit_findings(restaurant, dishes, company, owner):
    findings = list(analyze_restaurant_name(restaurant.get('nombre'))['reasons'])
    for key, label in [('descripcion', 'descripción'), ('direccion', 'dirección'), ('distrito', 'distrito'), ('telefono', 'teléfono'), ('tipo_cocina', 'tipo de cocina')]:
        if not str(restaurant.get(key) or '').strip():
            findings.append('Falta registrar: ' + label + '.')
    if not restaurant.get('hora_apertura') or not restaurant.get('hora_cierre'):
        findings.append('El horario está incompleto.')
    if not valid_number(restaurant.get('latitud'), -90, 90) or not valid_number(restaurant.get('longitud'), -180, 180):
        findings.append('La ubicación del mapa está incompleta o sus coordenadas no son válidas.')
    if not safe_image_url(restaurant.get('url_imagen')):
        findings.append('No hay una imagen de portada con una dirección válida.')
    if not company:
        findings.append('No se encontró la empresa asociada.')
    elif company.get('estado') in {'suspended', 'archived'}:
        findings.append('La empresa está suspendida o archivada; revisa su situación.')
    if not owner:
        findings.append('No se encontró el propietario asociado.')
    if restaurant.get('suspendido') or restaurant.get('rechazado'):
        findings.append('El restaurante está suspendido o rechazado.')
    if not dishes:
        findings.append('La carta aún no tiene platos registrados.')
    for dish in dishes:
        label = str(dish.get('nombre') or ('Plato #' + str(dish.get('id_plato'))))
        if not valid_number(dish.get('precio'), 0):
            findings.append(label + ': precio ausente o inválido.')
        if not str(dish.get('nombre') or '').strip():
            findings.append(label + ': falta el nombre.')
        if analyze_restaurant_name(dish.get('nombre'))['flagged']:
            findings.append(label + ': revisa el nombre del plato.')
    return findings

@bp.get('/moderaciones/<int:restaurant_id>/detalle')
@workspace_errors
@login_required
@role_required('admin')
def restaurant_audit(restaurant_id):
    restaurant = RestaurantesRepository.get_by_id(restaurant_id)
    if not restaurant:
        raise WorkspaceError('Restaurante no encontrado.', 404)
    company = EmpresasRepository.get_by_id(restaurant['id_empresa']) if restaurant.get('id_empresa') else None
    owner = UsuariosRepository.get_by_id(restaurant['id_propietario']) if restaurant.get('id_propietario') else None
    # Pass only review-relevant account fields to the template.
    owner = {key: owner.get(key) for key in ('id_usuario', 'nombre_mostrar', 'nombre_usuario', 'correo', 'estado_cuenta')} if owner else None
    dishes = PlatosRepository.list_by_restaurante(restaurant_id)
    tags = [('Etiquetas', RestaurantesEtiquetasRepository.list_for(restaurant_id)),
            ('Servicios y características', RestaurantesCaracteristicasRepository.list_for(restaurant_id)),
            ('Opciones dietéticas', RestaurantesRestriccionesDieteticasRepository.list_for(restaurant_id)),
            ('Canales de atención', RestaurantesCanalesMercadoRepository.list_for(restaurant_id))]
    messages = ModeracionesRepository.list_by_contenido('restaurante_mensaje', restaurant_id)
    events = EventosAuditoriaRepository.list_by_resource('restaurante', str(restaurant_id), limit=100)
    findings = audit_findings(restaurant, dishes, company, owner)
    return render_template('admin/restaurant_audit.html', restaurant=restaurant, company=company,
        owner=owner, dishes=dishes, tags=tags, messages=messages, events=events, findings=findings,
        review=analyze_restaurant_name(restaurant.get('nombre')), image_url=safe_image_url(restaurant.get('url_imagen')),
        can_approve=restaurant.get('estado') == 'pending_review' and not restaurant.get('suspendido') and not restaurant.get('rechazado'))
