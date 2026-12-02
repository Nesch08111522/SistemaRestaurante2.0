from tests.test_qa_regression import app, data, sign_in
from tests.test_copilot_discovery import catalogue
# Load the provider wrapper before the shared catalogue fixture replaces it.
from importlib import import_module
import_module('app.services.natural_search')


def test_copilot_distinguishes_grilled_chicken_from_other_chicken(app, data, catalogue, monkeypatch):
    monkeypatch.setattr('app.repositories.platos.PlatosRepository.list_recomendables', lambda: [
        {'id_plato': 1, 'id_restaurante': 1, 'nombre': 'Pollo a la brasa', 'precio': 29},
        {'id_plato': 2, 'id_restaurante': 1, 'nombre': 'Arroz chaufa de pollo', 'precio': 23},
    ])
    client = app.test_client()
    sign_in(client)
    response = client.post('/api/copilot/chat', json={'message': 'quiero pollo a la brasa'})
    assert response.status_code == 200
    assert [row['dish'] for row in response.json['restaurants']] == ['Pollo a la brasa']


def test_copilot_does_not_substitute_unrelated_chicken(app, data, catalogue, monkeypatch):
    monkeypatch.setattr('app.repositories.platos.PlatosRepository.list_recomendables', lambda: [
        {'id_plato': 2, 'id_restaurante': 1, 'nombre': 'Arroz chaufa de pollo', 'precio': 23},
    ])
    client = app.test_client()
    sign_in(client)
    response = client.post('/api/copilot/chat', json={'message': 'quiero pollo a la brasa'})
    assert response.status_code == 200
    assert response.json['restaurants'] == []
    assert 'No encontré' in response.json['reply']


def test_copilot_understands_chinese_cuisine_from_business_catalogue(app, data, catalogue, monkeypatch):
    catalogue[0]['tipo_cocina'] = 'Chifa peruano-chino'
    monkeypatch.setattr('app.repositories.platos.PlatosRepository.list_recomendables', lambda: [
        {'id_plato': 1, 'id_restaurante': 1, 'nombre': 'Arroz chaufa', 'precio': 24},
        {'id_plato': 2, 'id_restaurante': 2, 'nombre': 'Ceviche', 'precio': 30},
    ])
    client = app.test_client()
    sign_in(client)
    response = client.post('/api/copilot/chat', json={'message': 'comida china por menos de 30 soles'})
    assert response.status_code == 200
    assert [row['dish'] for row in response.json['restaurants']] == ['Arroz chaufa']
