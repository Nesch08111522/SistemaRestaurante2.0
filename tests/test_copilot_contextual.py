from datetime import datetime
from zoneinfo import ZoneInfo

from app.services.copilot_context import interpret_filters, compatible_diet, category_matches, opening_status, service_matches
from tests.test_qa_regression import app, data, sign_in


def test_context_filters_singular_categories_and_followup():
    filters = interpret_filters(['recomiéndame platos', '¿qué platos tienen de fondo?', '¿y sin gluten?'])
    assert filters.category == 'fondo'
    assert filters.dietary == {'sin gluten'}
    assert category_matches({'categoria': 'Plato Principal'}, filters.category)
    assert not category_matches({'categoria': 'Bebida'}, filters.category)


def test_allergen_requires_explicit_declaration_and_rejects_conflicts():
    filters = interpret_filters(['soy alérgico al maní'])
    assert not compatible_diet({'alergenos': [], 'restricciones_dieteticas': []}, filters)
    assert not compatible_diet({'alergenos': ['Maní'], 'restricciones_dieteticas': ['sin maní']}, filters)
    assert compatible_diet({'alergenos': [], 'restricciones_dieteticas': ['sin maní']}, filters)


def test_opening_overnight_and_unknown():
    now = datetime(2026, 12, 2, 0, 45, tzinfo=ZoneInfo('America/Lima'))
    assert opening_status({'hora_apertura': '18:00', 'hora_cierre': '01:00'}, now) == 'closing'
    assert opening_status({'hora_apertura': '08:00', 'hora_cierre': '18:00'}, now) == 'closed'
    assert opening_status({}, now) == 'unknown'


def test_delivery_requires_registered_modality():
    filters = interpret_filters(['quiero delivery'])
    assert service_matches({'modalidad_servicio': 'delivery_only'}, filters)
    assert not service_matches({'modalidad_servicio': 'pickup_only'}, filters)
    assert not service_matches({}, filters)


def test_endpoint_filters_diet_conservatively(app, data, monkeypatch):
    monkeypatch.setattr('app.repositories.platos.PlatosRepository.list_recomendables', lambda: [
        {'id_plato': 1, 'id_restaurante': 1, 'nombre': 'Opción declarada', 'precio': 20, 'restricciones_dieteticas': ['sin gluten'], 'alergenos': []},
        {'id_plato': 2, 'id_restaurante': 1, 'nombre': 'Sin información', 'precio': 18, 'restricciones_dieteticas': [], 'alergenos': []},
        {'id_plato': 3, 'id_restaurante': 1, 'nombre': 'Conflicto', 'precio': 16, 'restricciones_dieteticas': ['sin gluten'], 'alergenos': ['gluten']},
    ])
    client = app.test_client(); sign_in(client)
    response = client.post('/api/copilot/chat', json={'message': 'Recomiéndame platos sin gluten'})
    assert response.status_code == 200
    assert [row['dish'] for row in response.json['restaurants']] == ['Opción declarada']
    assert 'contaminación cruzada' in response.json['reply']


def test_followup_with_spanish_question_mark_is_filtered(app, data, monkeypatch):
    monkeypatch.setattr('app.repositories.platos.PlatosRepository.list_recomendables', lambda: [
        {'id_plato': 1, 'id_restaurante': 1, 'nombre': 'Plato declarado', 'precio': 20, 'restricciones_dieteticas': ['sin gluten'], 'alergenos': []},
        {'id_plato': 2, 'id_restaurante': 1, 'nombre': 'Sin declaración', 'precio': 15},
    ])
    client = app.test_client(); sign_in(client)
    response = client.post('/api/copilot/chat', json={'message': '¿y sin gluten?', 'history': [
        {'role': 'user', 'content': 'Recomiéndame platos hasta 30 soles'},
        {'role': 'assistant', 'content': 'Aquí hay opciones.'}]})
    assert response.status_code == 200
    assert [row['dish'] for row in response.json['restaurants']] == ['Plato declarado']
    assert response.json['filters']['max_price'] == '30'
