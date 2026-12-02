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


@pytest.mark.parametrize('role', ['diner', 'business_owner', 'manager', 'kitchen', 'admin'])
def test_all_roles_can_find_dishes_and_real_address(app, data, catalogue, monkeypatch, role):
    from app.repositories.platos import PlatosRepository
    data[0]['rol'] = role
    catalogue[1].update(direccion='Av. Mar 123', latitud=-8.11, longitud=-79.03)
    monkeypatch.setattr(PlatosRepository, 'list_recomendables', lambda: [
        {'id_plato': 11, 'id_restaurante': 2, 'restaurante_nombre': 'Mar Azul', 'nombre': 'Ceviche', 'precio': 28, 'categoria': 'Mariscos'},
    ])
    client = app.test_client(); sign_in(client)
    response = client.post('/api/copilot/chat', json={'message': 'Quiero ceviche cerca', 'location': {'latitud': -8.11, 'longitud': -79.03}})
    assert response.status_code == 200
    assert response.json['restaurants'][0]['dish'] == 'Ceviche'
    assert response.json['restaurants'][0]['address'] == 'Av. Mar 123'
    assert response.json['restaurants'][0]['distance_km'] == 0


def test_copilot_near_without_location_never_claims_proximity(app, data, catalogue, monkeypatch):
    from app.repositories.platos import PlatosRepository
    monkeypatch.setattr(PlatosRepository, 'list_recomendables', lambda: [
        {'id_plato': 11, 'id_restaurante': 2, 'restaurante_nombre': 'Mar Azul', 'nombre': 'Ceviche', 'precio': 28, 'categoria': 'Mariscos'},
    ])
    client = app.test_client(); sign_in(client)
    response = client.post('/api/copilot/chat', json={'message': 'Quiero ceviche cerca'})
    assert 'No recibí tu ubicación' in response.json['reply']


def test_copilot_rejects_invalid_coordinates(app, data):
    client = app.test_client(); sign_in(client)
    response = client.post('/api/copilot/chat', json={'message': 'Restaurantes cerca', 'location': {'latitud': 999, 'longitud': 0}})
    assert response.status_code == 400


def test_criollo_names_real_dish_at_marine_restaurant(app, data, catalogue, monkeypatch):
    from app.repositories.platos import PlatosRepository
    monkeypatch.setattr(PlatosRepository, 'list_recomendables', lambda: [
        {'id_plato': 11, 'id_restaurante': 2, 'restaurante_nombre': 'Mar Azul', 'nombre': 'Ají de gallina', 'descripcion': 'Pollo con arroz', 'precio': 28},
    ])
    client = app.test_client(); sign_in(client)
    response = client.post('/api/copilot/chat', json={'message': 'Recomiéndame comida criolla'})
    assert response.json['restaurants'][0]['dish'] == 'Ají de gallina'
    assert 'plato criollo' in response.json['reply']
    assert 'más de un tipo de cocina' in response.json['reply']


def test_marine_does_not_recommend_chifa_without_marine_dish(app, data, catalogue, monkeypatch):
    from app.repositories.platos import PlatosRepository
    catalogue.append(dict(id_restaurante=6, nombre='Chifa Gran Mar', estado_publicacion='published', estado='active', tipo_cocina='Chifa'))
    monkeypatch.setattr(PlatosRepository, 'list_recomendables', lambda: [
        {'id_plato': 15, 'id_restaurante': 6, 'restaurante_nombre': 'Chifa Gran Mar', 'nombre': 'Arroz chaufa de pollo', 'categoria': 'Chifa', 'precio': 25},
    ])
    client = app.test_client(); sign_in(client)
    response = client.post('/api/copilot/chat', json={'message': 'Recomiéndame comida marina'})
    assert response.json['restaurants'] == []
    assert 'No encontré' in response.json['reply']


def test_fresh_restaurant_request_does_not_inherit_old_cuisine(app, data, catalogue):
    client = app.test_client(); sign_in(client)
    response = client.post('/api/copilot/chat', json={'message': 'restaurantes de comida criolla', 'history': [
        {'role': 'user', 'content': 'Recomienda chifas'}, {'role': 'assistant', 'content': 'Aquí tienes opciones.'}]})
    assert response.json['filters']['cuisine'] == 'crioll'
    assert [row['name'] for row in response.json['restaurants']] == ['Sazón de Trujillo', 'Criollo de Lima']
    assert all('dish' not in row for row in response.json['restaurants'])


def test_asking_my_location_is_not_a_dish_recommendation(app, data, catalogue):
    client = app.test_client(); sign_in(client)
    response = client.post('/api/copilot/chat', json={'message': 'qpuedes decirme mi ubicación', 'history': [
        {'role': 'user', 'content': 'restaurantes de comida criolla'}, {'role': 'assistant', 'content': 'Opciones.'}],
        'location': {'latitud': -8.11, 'longitud': -79.03}})
    assert response.json['source'] == 'browser_location'
    assert response.json['restaurants'] == []
    assert '-8.11000' in response.json['reply']
    assert 'dirección o distrito verificados' in response.json['reply']


def test_fresh_nearby_restaurants_reset_history_and_order_by_distance(app, data, catalogue):
    catalogue[0].update(latitud=-8.12, longitud=-79.03)
    catalogue[1].update(latitud=-8.11, longitud=-79.03)
    client = app.test_client(); sign_in(client)
    response = client.post('/api/copilot/chat', json={'message': 'puedes decirme donde estoy? que restaurantes hay cerca mio?',
        'history': [{'role': 'user', 'content': 'restaurantes de comida criolla'}],
        'location': {'latitud': -8.11, 'longitud': -79.03}})
    assert response.json['filters']['cuisine'] == ''
    assert response.json['restaurants'][0]['name'] == 'Mar Azul'
    assert response.json['restaurants'][0]['distance_km'] == 0
    assert 'ubicación aproximada' in response.json['reply']


@pytest.mark.parametrize('budget,expected', [(30, {'Arroz blanco', 'Papa a la huancaína'}), (50, {'Arroz blanco', 'Papa a la huancaína', 'Lomo saltado'}), (90, {'Arroz blanco', 'Papa a la huancaína', 'Lomo saltado', 'Pescado especial'})])
def test_budget_recommends_multiple_real_dishes_per_restaurant(app, data, catalogue, monkeypatch, budget, expected):
    from app.repositories.platos import PlatosRepository
    monkeypatch.setattr(PlatosRepository, 'list_recomendables', lambda: [
        {'id_plato': 1, 'id_restaurante': 1, 'restaurante_nombre': 'Sazón de Trujillo', 'nombre': 'Arroz blanco', 'categoria': 'Guarnición', 'precio': 7},
        {'id_plato': 2, 'id_restaurante': 1, 'restaurante_nombre': 'Sazón de Trujillo', 'nombre': 'Papa a la huancaína', 'precio': 18},
        {'id_plato': 3, 'id_restaurante': 1, 'restaurante_nombre': 'Sazón de Trujillo', 'nombre': 'Lomo saltado', 'precio': 45},
        {'id_plato': 4, 'id_restaurante': 2, 'restaurante_nombre': 'Mar Azul', 'nombre': 'Pescado especial', 'precio': 80},
    ])
    client = app.test_client(); sign_in(client)
    response = client.post('/api/copilot/chat', json={'message': f'comidas y platos con un presupuesto de {budget} soles'})
    assert response.status_code == 200
    assert {card['dish'] for card in response.json['restaurants']} == expected
    assert response.json['filters']['max_price'] == str(budget)
    assert response.json['restaurants'][0]['dish'] != 'Arroz blanco'
    assert f'hasta S/ {budget}' in response.json['reply']


def test_con_soles_and_followup_budget_prioritize_meals_and_multiple_restaurants(app, data, catalogue, monkeypatch):
    from app.repositories.platos import PlatosRepository
    monkeypatch.setattr(PlatosRepository, 'list_recomendables', lambda: [
        {'id_plato': 1, 'id_restaurante': 1, 'nombre': 'Arroz blanco', 'categoria': 'Guarnición', 'precio': 7},
        {'id_plato': 2, 'id_restaurante': 1, 'nombre': 'Té jazmín', 'categoria': 'Bebidas', 'precio': 10},
        {'id_plato': 3, 'id_restaurante': 1, 'nombre': 'Lomo saltado', 'categoria': 'Plato principal', 'precio': 45},
        {'id_plato': 4, 'id_restaurante': 2, 'nombre': 'Ceviche', 'categoria': 'Plato principal', 'precio': 40},
        {'id_plato': 5, 'id_restaurante': 1, 'nombre': 'Parrilla', 'categoria': 'Plato principal', 'precio': 80},
    ])
    client = app.test_client(); sign_in(client)
    first = client.post('/api/copilot/chat', json={'message': 'recomienda restaurantes con platos que pueda permitirme con 50 soles'})
    assert first.json['filters']['max_price'] == '50'
    assert {x['name'] for x in first.json['restaurants'][:2]} == {'Sazón de Trujillo', 'Mar Azul'}
    assert all(x['dish'] not in {'Arroz blanco', 'Té jazmín', 'Parrilla'} for x in first.json['restaurants'][:2])
    second = client.post('/api/copilot/chat', json={'message': 'y con 100 soles', 'history': [
        {'role': 'user', 'content': 'recomienda restaurantes con platos que pueda permitirme con 50 soles'},
        {'role': 'assistant', 'content': first.json['reply']}]})
    assert second.json['filters']['max_price'] == '100'
    assert any(x['dish'] == 'Parrilla' for x in second.json['restaurants'])
    assert all(float(x['dish_price']) <= 100 for x in second.json['restaurants'])


def test_conversation_keeps_then_forgets_budget_and_matches_requested_dish(app, data, catalogue, monkeypatch):
    from app.repositories.platos import PlatosRepository
    monkeypatch.setattr(PlatosRepository, 'list_recomendables', lambda: [
        {'id_plato': 1, 'id_restaurante': 1, 'nombre': 'Ensalada ligera de papa', 'descripcion': 'Papa y verduras', 'precio': 35},
        {'id_plato': 2, 'id_restaurante': 2, 'nombre': 'Papa a la Huancaína Clásica', 'descripcion': 'Papa amarilla', 'precio': 65},
        {'id_plato': 3, 'id_restaurante': 2, 'nombre': 'Lomo saltado', 'descripcion': 'Con papa frita', 'precio': 42},
    ])
    client = app.test_client(); sign_in(client)
    prior = [{'role': 'user', 'content': 'recomienda restaurantes con platos que pueda permitirme con 50 soles'},
             {'role': 'assistant', 'content': 'Opciones disponibles.'}]
    light = client.post('/api/copilot/chat', json={'message': 'pero quiero algo ligero', 'history': prior})
    assert light.json['filters']['max_price'] == '50'
    assert [x['dish'] for x in light.json['restaurants']] == ['Ensalada ligera de papa']
    prior += [{'role': 'user', 'content': 'pero quiero algo ligero'}, {'role': 'assistant', 'content': 'Encontré opciones.'}]
    potato = client.post('/api/copilot/chat', json={'message': 'no hay algo con papa?', 'history': prior})
    assert potato.json['filters']['max_price'] == '50'
    assert [x['dish'] for x in potato.json['restaurants']] == ['Ensalada ligera de papa']
    prior += [{'role': 'user', 'content': 'no hay algo con papa?'}, {'role': 'assistant', 'content': 'Encontré opciones.'}]
    exact = client.post('/api/copilot/chat', json={'message': 'olvida el presupuesto de 50 soles, dime si hay restaurantes que ofrezcan papa a la huancaina', 'history': prior})
    assert exact.json['filters']['max_price'] is None
    assert [x['dish'] for x in exact.json['restaurants']] == ['Papa a la Huancaína Clásica']


def test_requested_papa_does_not_return_unrelated_dishes(app, data, catalogue, monkeypatch):
    from app.repositories.platos import PlatosRepository
    monkeypatch.setattr(PlatosRepository, 'list_recomendables', lambda: [
        {'id_plato': 2, 'id_restaurante': 2, 'nombre': 'Arroz chaufa', 'precio': 25},
    ])
    client = app.test_client(); sign_in(client)
    response = client.post('/api/copilot/chat', json={'message': 'restaurantes que ofrecen papa a la huancaina'})
    assert response.json['restaurants'] == []
    assert 'No encontré' in response.json['reply']
