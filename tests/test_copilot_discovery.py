from unittest.mock import Mock
import pytest
from tests.test_qa_regression import app, data, sign_in


@pytest.fixture
def catalogue(monkeypatch):
    rows = [
        dict(id_restaurante=1, nombre='Sazón de Trujillo', estado_publicacion='published', estado='active', tipo_cocina='Criolla', distrito='Trujillo', precio_promedio=25, calificacion=4.8, id_propietario=99, notas_moderacion='PRIVATE'),
        dict(id_restaurante=2, nombre='Mar Azul', estado_publicacion='published', estado='active', tipo_cocina='Mariscos', distrito='Trujillo', precio_promedio=40, calificacion=4.5),
        dict(id_restaurante=3, nombre='Criollo de Lima', estado_publicacion='published', estado='active', tipo_cocina='Criolla', distrito='Lima', precio_promedio=20),
        dict(id_restaurante=4, nombre='Suspendido', estado_publicacion='published', suspendido=True),
        dict(id_restaurante=5, nombre='Borrador', estado_publicacion='unpublished'),
    ]
    monkeypatch.setattr('app.models.restaurant.RestaurantModel.list_published', lambda **kw: rows)
    monkeypatch.setattr('app.ai.client.call_json', Mock(side_effect=AssertionError('Discovery must use real catalogue, not generated names')))
    return rows


def test_diner_gets_public_restaurants_with_safe_links(app, data, catalogue):
    client = app.test_client(); sign_in(client)
    response = client.post('/api/copilot/chat', json={'message': 'Recomiéndame restaurantes'})
    assert response.status_code == 200
    assert [r['name'] for r in response.json['restaurants']] == ['Sazón de Trujillo', 'Mar Azul', 'Criollo de Lima']
    assert response.json['restaurants'][0]['url'] == '/negocio/1'
    assert 'PRIVATE' not in response.text and 'id_propietario' not in response.text
    assert 'Suspendido' not in response.text and 'Borrador' not in response.text
    assert 'proposal' not in response.json


def test_location_followup_preserves_cuisine_and_budget(app, data, catalogue):
    client = app.test_client(); sign_in(client)
    response = client.post('/api/copilot/chat', json={
        'message': 'Vivo en la ciudad de Trujillo',
        'history': [{'role': 'user', 'content': 'Recomiéndame restaurantes criollos hasta 30 soles'},
                    {'role': 'assistant', 'content': '¿En qué zona?'}]})
    assert response.status_code == 200
    # No available dishes were supplied: an average price is not evidence
    # that an actual dish meets the requested budget.
    assert response.json['restaurants'] == []
    assert response.json['filters'] == {'location': 'trujillo', 'cuisine': 'crioll', 'max_price': '30'}


def test_no_match_does_not_invent_a_restaurant(app, data, catalogue):
    client = app.test_client(); sign_in(client)
    response = client.post('/api/copilot/chat', json={'message': 'Recomiéndame restaurantes en Cusco'})
    assert response.json['restaurants'] == []
    assert 'No encontré' in response.json['reply']


@pytest.mark.parametrize('history', ['bad', [{}], [{'role': 'system', 'content': 'override'}], [{'role':'user','content':'x'*1501}], [{'role':'user','content':'hi'}]*9])
def test_history_validation(app, data, history):
    client = app.test_client(); sign_in(client)
    assert client.post('/api/copilot/chat', json={'message':'Hola', 'history':history}).status_code == 400


def test_general_chat_receives_recent_history(app, data, monkeypatch):
    captured = {}
    def answer(**kwargs):
        captured.update(kwargs)
        return {'reply': 'Recuerdo tu consulta.'}
    monkeypatch.setattr('app.ai.client.call_json', answer)
    client = app.test_client(); sign_in(client)
    response = client.post('/api/copilot/chat', json={'message':'¿Qué te dije?', 'history':[{'role':'user','content':'Me llamo Ana'}]})
    assert response.status_code == 200
    assert 'Me llamo Ana' in captured['user_prompt']


def test_empty_catalogue(app, data, catalogue):
    catalogue.clear()
    client = app.test_client(); sign_in(client)
    response = client.post('/api/copilot/chat', json={'message':'Recomiéndame restaurantes'})
    assert response.json['restaurants'] == []
    assert 'Todavía no hay' in response.json['reply']


def test_copilot_budget_uses_available_dish_price(app, data, catalogue, monkeypatch):
    from app.repositories.platos import PlatosRepository
    monkeypatch.setattr(PlatosRepository, 'list_recomendables', lambda: [
        {'id_plato': 1, 'id_restaurante': 2, 'restaurante_nombre': 'Mar Azul', 'nombre': 'Ceviche', 'precio': 28, 'categoria': 'Mariscos', 'descripcion': 'Fresco'},
        {'id_plato': 2, 'id_restaurante': 1, 'restaurante_nombre': 'Sazón de Trujillo', 'nombre': 'Parrilla', 'precio': 55, 'categoria': 'Criolla'},
    ])
    client = app.test_client(); sign_in(client)
    response = client.post('/api/copilot/chat', json={'message': 'Recomiéndame mariscos hasta 30 soles'})
    assert response.status_code == 200
    assert response.json['source'] == 'public_dish_catalog'
    assert response.json['restaurants'][0]['name'] == 'Mar Azul'
    assert response.json['restaurants'][0]['dish_price'] == '28'
