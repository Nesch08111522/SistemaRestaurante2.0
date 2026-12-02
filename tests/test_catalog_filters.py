import pytest

from app.services.catalog_filters import filter_dishes
from tests.test_qa_regression import app, data


@pytest.fixture
def dishes(monkeypatch):
    rows = [
        dict(id_plato=1, id_restaurante=1, restaurante_nombre='QA restaurante', restaurante_cocina='Criolla', nombre='Ensalada', precio=25, categoria='Entrada', restricciones_dieteticas=['vegano', 'sin gluten'], ingredientes=['verduras'], alergenos=[]),
        dict(id_plato=2, id_restaurante=1, restaurante_nombre='QA restaurante', restaurante_cocina='Criolla', nombre='Pasta', precio=15, categoria='Fondo', restricciones_dieteticas=[], ingredientes=['trigo'], alergenos=['gluten']),
        dict(id_plato=3, id_restaurante=1, restaurante_nombre='QA restaurante', restaurante_cocina='Criolla', nombre='Pasta especial', precio=35, categoria='Fondo', restricciones_dieteticas=['sin gluten'], ingredientes=['harina de trigo'], alergenos=[]),
        dict(id_plato=4, id_restaurante=1, restaurante_nombre='QA restaurante', restaurante_cocina='Criolla', nombre='Sopa', precio=18, categoria='Entrada', restricciones_dieteticas=[], ingredientes=[], alergenos=[]),
    ]
    monkeypatch.setattr('app.repositories.platos.PlatosRepository.list_recomendables', lambda **_: rows)
    return rows


def test_combined_filters_require_the_same_dish(dishes):
    assert [p['id_plato'] for p in filter_dishes(dishes, maximum='30', category='entrada', cuisine='criolla', dietary='vegano')] == [1]
    assert filter_dishes(dishes, maximum='20', category='Fondo', dietary='vegano') == []


def test_allergen_filters_require_explicit_and_consistent_declaration(dishes):
    assert [p['id_plato'] for p in filter_dishes(dishes, allergen='gluten', allergen_mode='avoid')] == [1]
    assert [p['id_plato'] for p in filter_dishes(dishes, allergen='gluten', allergen_mode='contains')] == [2, 3]
    assert [p['id_plato'] for p in filter_dishes(dishes, dietary='sin gluten')] == [1]


def test_declared_lactose_free_with_unconfirmed_cheese_is_excluded(dishes):
    from app.services.copilot_context import compatible_diet, Filters
    dish = dict(dishes[0], ingredientes=['queso'], restricciones_dieteticas=['sin lactosa'])
    assert filter_dishes([dish], dietary='sin lactosa') == []
    assert not compatible_diet(dish, Filters(dietary={'sin lactosa'}, allergens={'lactosa'}))


def test_milk_allergy_is_not_proven_safe_by_lactose_free_label():
    from app.services.copilot_context import compatible_diet, Filters
    dish = {'restricciones_dieteticas': ['sin lactosa'], 'alergenos': [], 'ingredientes': []}
    assert not compatible_diet(dish, Filters(allergens={'leche'}))


def test_lactose_discovery_distinguishes_unknown_from_confirmed(dishes):
    dishes[1]['ingredientes'] = ['queso']
    dishes[2]['descripcion'] = 'Preparado con leche evaporada'
    dishes[3]['restricciones_dieteticas'] = ['sin lactosa']
    assert [p['id_plato'] for p in filter_dishes(dishes, dietary='sin lactosa orientativa')] == [1, 4]
    assert [p['id_plato'] for p in filter_dishes(dishes, dietary='sin lactosa')] == [4]
    # Other selected filters must still apply to the same candidate.
    assert filter_dishes(dishes, dietary='sin lactosa orientativa', allergen='gluten', allergen_mode='avoid') == [dishes[0]]


def test_recommendation_allows_clearly_unconfirmed_lactose_discovery(app, data, dishes, monkeypatch):
    monkeypatch.setattr('app.ai.client._registrar_decision', lambda **_: None)
    dishes[1]['ingredientes'] = ['leche']
    response = app.test_client().post('/descubrir/api/recommend', json={'filters': {'dieta': 'sin lactosa orientativa'}})
    assert response.status_code == 200
    assert response.json['catalogo_total'] == 3


@pytest.mark.parametrize('params', [dict(minimum='31', maximum='30'), dict(maximum='-1'), dict(allergen_mode='avoid'), dict(allergen='gluten', allergen_mode='bad')])
def test_invalid_filters_fail(params, dishes):
    with pytest.raises(ValueError):
        filter_dishes(dishes, **params)


def test_catalog_endpoints_filter_consistently(app, data, dishes):
    client = app.test_client()
    params = {'max_price': '30', 'plato_categoria': 'Entrada', 'dieta': 'vegano'}
    response = client.get('/descubrir/api/dishes', query_string=params)
    assert response.status_code == 200
    assert [p['id_plato'] for p in response.json['platos']] == [1]
    response = client.get('/descubrir/api/restaurants', query_string=params)
    assert response.status_code == 200
    assert response.json['total'] == 1
    params['max_price'] = '20'
    assert client.get('/descubrir/api/restaurants', query_string=params).json['total'] == 0
    assert client.get('/descubrir/api/dishes?min_price=30&max_price=20').status_code == 400


def test_recommendation_respects_selected_filters(app, data, dishes, monkeypatch):
    monkeypatch.setattr('app.ai.client._registrar_decision', lambda **_: None)
    response = app.test_client().post('/descubrir/api/recommend', json={
        'filters': {'max_price': '30', 'dieta': 'vegano', 'alergeno': 'gluten', 'alergeno_modo': 'avoid'}
    })
    assert response.status_code == 200
    assert response.json['catalogo_total'] == 1
    assert [item['id'] for item in response.json['recomendacion']['items']] == [1]
