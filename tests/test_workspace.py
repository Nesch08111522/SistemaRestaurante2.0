"""Private-system tests. Existing fixture forbids all real database connections."""
import re
from pathlib import Path
import pytest
from tests.test_qa_regression import app, data, sign_in


def test_workspace_requires_login(app):
    response = app.test_client().get('/auth/inicio')
    assert response.status_code == 302
    assert '/auth/login' in response.location


@pytest.mark.parametrize('role', ['diner','business_owner','manager','waiter','kitchen','admin'])
def test_workspace_has_role_navigation_and_no_public_assets(app,data,role):
    data[0]['rol'] = role
    with app.test_client() as client:
        sign_in(client)
        response = client.get('/auth/inicio')
        assert response.status_code == 200
        assert '/mi-cocina' not in response.text
        assert 'Cocina en casa' not in response.text
        assert 'css/workspace.css' in response.text
        assert 'css/site.css' not in response.text
        assert ('href="/admin/"' in response.text) == (role == 'admin')
        assert ('href="/salon/"' in response.text) == (role in {'business_owner','manager','waiter','admin'})
        for asset in re.findall(r'(?:href|src)="(/static/[^"?]+)', response.text):
            assert client.get(asset).status_code == 200, asset


def test_logout_get_does_not_change_session(app,data):
    with app.test_client() as client:
        sign_in(client)
        assert client.get('/auth/logout').status_code == 200
        with client.session_transaction() as session:
            assert session['user_id'] == 1
        assert client.post('/auth/logout').status_code == 302
        with client.session_transaction() as session:
            assert 'user_id' not in session


def test_login_enters_private_workspace(app,data):
    response=app.test_client().post('/auth/login',data={'username':'qa','password':'QA-only-pass123'})
    assert response.location.endswith('/auth/inicio')


def test_diner_navigation_destinations_and_return_link(app, data, monkeypatch):
    monkeypatch.setattr('app.repositories.operations.OperationsRepository.catalog', lambda *a: [])
    monkeypatch.setattr('app.models.order.OrderModel.list_by_usuario', lambda *a, **k: [])
    monkeypatch.setattr('app.models.favorite.FavoriteModel.list_by_usuario', lambda *a, **k: [])
    monkeypatch.setattr('app.models.notification.NotificationModel.list_by_usuario', lambda *a, **k: [])
    monkeypatch.setattr('app.models.review.ReviewModel.list_by_usuario', lambda *a, **k: [])
    monkeypatch.setattr('app.models.search_history.SearchHistoryModel.get_full',
                        lambda *a: {'busquedas': [], 'envios': []})
    with app.test_client() as client:
        sign_in(client)
        home = client.get('/auth/inicio')
        nav = re.search(r'<nav class="ws-nav">(.*?)</nav>', home.text, re.S).group(1)
        destinations = re.findall(r'<a href="([^"]+)"', nav)
        assert '/copilot' in destinations
        for path in destinations:
            response = client.get(path)
            assert response.status_code == 200, path
            header = re.search(r'<header.*?</header>', response.text, re.S).group(0)
            assert 'Volver a SmartResto' in header
            assert 'href="/"' in header
            assert 'href="/auth/profile" aria-label="Mi perfil"' in header
        assert client.get('/').status_code == 200


def test_copilot_requires_session_and_validates_messages(app, data, monkeypatch):
    client = app.test_client()
    assert client.post('/api/copilot/chat', json={'message': 'Hola'}).status_code == 401
    sign_in(client)
    assert client.post('/api/copilot/chat', json={'message': ''}).status_code == 400
    assert client.post('/api/copilot/chat', json={'message': 'x' * 1001}).status_code == 400
    monkeypatch.setattr('app.ai.client.call_json', lambda **kwargs: {'reply': 'Hola', 'simulado': True})
    result = client.post('/api/copilot/chat', json={'message': 'Hola'})
    assert result.status_code == 200
    assert result.get_json()['reply'] == 'Hola'
    assert result.get_json()['simulado'] is True


def test_copilot_business_proposal_needs_explicit_confirmation(app, data, monkeypatch):
    data[0]['rol'] = 'business_owner'
    restaurant = {'id_restaurante': 9, 'id_propietario': 1, 'nombre': 'La Llama', 'promocion_texto': 'Antes'}
    # The blueprint imports the repository lazily, so patch its canonical target.
    monkeypatch.setattr('app.repositories.restaurantes.RestaurantesRepository.list_by_owner', lambda *_: [restaurant])
    monkeypatch.setattr('app.repositories.platos.PlatosRepository.list_by_restaurante', lambda *_: [])
    monkeypatch.setattr('app.repositories.restaurantes.RestaurantesRepository.get_by_id', lambda *_: restaurant)
    saved = []
    monkeypatch.setattr('app.repositories.restaurantes.RestaurantesRepository.update_fields', lambda *args: saved.append(args) or restaurant)
    monkeypatch.setattr('app.ai.client.call_json', lambda **_: {'reply': 'Propongo este texto.', 'proposal': {
        'action': 'restaurant_promo', 'restaurant_id': 9, 'text': 'Menú de temporada'}})
    with app.test_client() as client:
        sign_in(client)
        answer = client.post('/api/copilot/chat', json={'message': 'Cambia mi promoción'})
        assert answer.status_code == 200
        proposal = answer.json['proposal']
        prepared = client.post('/api/copilot/actions/prepare', json=proposal)
        assert prepared.status_code == 200
        assert saved == []
        assert client.post('/api/copilot/actions/confirm', json={'confirm': False, 'token': prepared.json['token']}).status_code == 400
        confirmed = client.post('/api/copilot/actions/confirm', json={'confirm': True, 'token': prepared.json['token']})
        assert confirmed.status_code == 200
        assert saved == [(9, {'promocion_texto': 'Menú de temporada'})]


def test_copilot_admin_receives_safe_moderation_summary(app, data, monkeypatch):
    data[0]['rol'] = 'admin'
    pending = [{'id_restaurante': 8, 'id_empresa': 3, 'nombre': 'Pendiente QA',
                'estado': 'pending_review', 'estado_publicacion': 'unpublished'}]
    monkeypatch.setattr('app.repositories.restaurantes.RestaurantesRepository.list_pending_review', lambda: pending)
    monkeypatch.setattr('app.repositories.empresas.EmpresasRepository.list_all', lambda **_: [
        {'id_empresa': 1, 'estado': 'active'}, {'id_empresa': 2, 'estado': 'pending_review'}])
    with app.test_client() as client:
        sign_in(client)
        response = client.post('/api/copilot/chat', json={'message': 'Resume moderación pendiente'})
    assert response.status_code == 200
    assert response.json['source'] == 'platform_moderation'
    assert 'Pendiente QA' in response.json['reply']
    assert 'incidencias' in response.json['reply']
