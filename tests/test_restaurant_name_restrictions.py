import importlib.util
from pathlib import Path
import pytest
from app.services import restaurant_name_moderation as screening
from tests.test_qa_regression import app, data, sign_in

@pytest.mark.parametrize('name',['Cocaína Grill','C0C41N4','Marihuana Café','Cannabis','Narcos','Tusi','MDMA','Pasta básica','Coca rosa','Sexo','Sex shop','Porno','Orgías','Prostíbulo','XXX','OnlyFans','P.O.R.N.O','S E X O','Restaurante SEXUAL'])
def test_restricted_names(name):
    review=screening.analyze_restaurant_name(name)
    assert review['blocked'] and review['flagged']

@pytest.mark.parametrize('name',['Martillo','Tornillos','Taladro','Ferretería','Los Huevones'])
def test_review_signals(name):
    review=screening.analyze_restaurant_name(name)
    assert review['flagged'] and not review['blocked']

@pytest.mark.parametrize('name',['Pollería','Pasta fresca','Coca Cola','Mate de coca','Hierba Buena','Tres Leches','La Disputa','Don Gilberto','Mar y Brasa','El Sexto Sabor','Conchas a la parmesana'])
def test_no_restriction_for_food_names(name):
    assert not screening.analyze_restaurant_name(name)['blocked']


@pytest.mark.parametrize('confirmed', [None, 'yes'])
def test_restricted_approval_rolls_back_even_when_confirmed(app, data, monkeypatch, confirmed):
    from contextlib import contextmanager
    data[0]['rol'] = 'admin'
    outcome = []
    @contextmanager
    def transaction():
        try:
            yield
        except Exception:
            outcome.append('rollback')
            raise
        else:
            outcome.append('commit')
    monkeypatch.setattr('app.blueprints.admin.shared_transaction', transaction)
    monkeypatch.setattr('app.repositories.restaurantes.RestaurantesRepository.approve_and_publish',
                        lambda _: dict(nombre='Cocaína y Sexo', id_empresa=1))
    audit = []
    monkeypatch.setattr('app.repositories.auditoria.EventosAuditoriaRepository.record', lambda **kw: audit.append(kw))
    with app.test_client() as client:
        sign_in(client)
        response = client.post('/admin/moderaciones/1/aprobar', data={'name_review_confirmed': confirmed} if confirmed else {})
    assert response.status_code == 409
    assert outcome == ['rollback']
    assert audit == []


def test_moderation_shows_block_and_no_approval_form(app, data, monkeypatch):
    monkeypatch.setattr('app.blueprints.admin.list_content_reviews', lambda: [])
    data[0]['rol'] = 'admin'
    monkeypatch.setattr('app.repositories.restaurantes.RestaurantesRepository.list_pending_review',
                        lambda: [dict(id_restaurante=1, id_empresa=1, nombre='Cocaína Grill')])
    with app.test_client() as client:
        sign_in(client)
        response = client.get('/admin/moderaciones')
    assert response.status_code == 200
    assert 'publicación bloqueada' in response.text
    assert 'Solicitar corrección' in response.text
    assert 'Aprobar y publicar' not in response.text
    assert 'name="name_review_confirmed"' not in response.text
