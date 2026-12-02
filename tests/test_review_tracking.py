from unittest.mock import Mock
from tests.test_qa_regression import app, data, sign_in


def test_tracking_requires_admin(app, data, monkeypatch):
    listing = Mock(return_value=[])
    monkeypatch.setattr('app.repositories.resena_seguimiento.ReviewTracking.available', lambda: True)
    monkeypatch.setattr('app.repositories.resena_seguimiento.ReviewTracking.list_admin', listing)
    client = app.test_client()
    assert client.get('/admin/resenas').status_code in (302, 401)
    sign_in(client)
    assert client.get('/admin/resenas').status_code == 403
    listing.assert_not_called()
    data[0]['rol'] = 'admin'
    assert client.get('/admin/resenas').status_code == 200
    listing.assert_called_once()


def test_moderation_requires_reason_confirmation_and_admin(app, data, monkeypatch):
    action = Mock(return_value=True)
    monkeypatch.setattr('app.repositories.resena_seguimiento.ReviewTracking.action', action)
    client = app.test_client(); sign_in(client)
    payload = {'action':'ocultar','reason':'spam','detail':'Publicidad repetida y no relacionada','confirm':'yes'}
    assert client.post('/admin/resenas/7/moderar', data=payload).status_code == 403
    data[0]['rol'] = 'admin'
    assert client.post('/admin/resenas/7/moderar', data={**payload, 'confirm':'no'}).status_code == 400
    assert client.post('/admin/resenas/7/moderar', data={**payload, 'reason':'critica_negativa'}).status_code == 400
    assert client.post('/admin/resenas/7/moderar', data=payload).status_code == 302
    action.assert_called_once_with(7, 1, 'ocultar', 'spam', payload['detail'])


def test_appeal_scoped_to_author_and_no_automatic_restoration(app, data, monkeypatch):
    action = Mock(return_value=False)
    monkeypatch.setattr('app.repositories.resena_seguimiento.ReviewTracking.action', action)
    client = app.test_client(); sign_in(client)
    response = client.post('/auth/reviews/7/apelar', data={'detail':'Solicito revisar esta decisión'})
    assert response.status_code == 404
    action.assert_called_once_with(7, 1, 'apelar', 'revision_autor', 'Solicito revisar esta decisión', author_only=True)


def test_admin_page_explains_unavailable_migration(app, data, monkeypatch):
    monkeypatch.setattr('app.repositories.resena_seguimiento.ReviewTracking.available', lambda: False)
    data[0]['rol'] = 'admin'
    client = app.test_client(); sign_in(client)
    response = client.get('/admin/resenas')
    assert response.status_code == 200
    assert 'Preparación pendiente' in response.text


def test_detail_distinguishes_local_comparison_from_blockchain_confirmation(app, data, monkeypatch):
    from app.services.traceability import review_hash
    monkeypatch.setenv('TRACEABILITY_PSEUDONYM_SECRET', 'a' * 32)
    review = {'id_resena': 7, 'id_usuario': 4, 'id_restaurante': 1, 'restaurante': 'QA',
              'calificacion': 1, 'comentario': 'Una crítica legítima', 'creado_en': '2026-12-01',
              'actualizado_en': '2026-12-01', 'visibilidad': 'publicada', 'pedido_registrado': False}
    review['hash_canonico'] = review_hash(review)
    monkeypatch.setattr('app.repositories.resena_seguimiento.ReviewTracking.detail', lambda _: review)
    monkeypatch.setattr('app.repositories.resena_seguimiento.ReviewTracking.history', lambda _: [])
    monkeypatch.setattr('app.repositories.resena_seguimiento.ReviewTracking.versions', lambda _: [])
    monkeypatch.setattr('app.repositories.resena_seguimiento.ReviewTracking.anchors', lambda _: [
        {'estado':'pendiente', 'creado_en':'2026-12-01', 'hash_canonico':review['hash_canonico'], 'hash_previo':None, 'hash_transaccion':None}])
    data[0]['rol'] = 'admin'; client = app.test_client(); sign_in(client)
    response = client.get('/admin/resenas/7')
    assert response.status_code == 200
    assert 'coincide con la última huella guardada' in response.text
    assert 'no consta como confirmada en blockchain' in response.text
    assert 'no consulta la red blockchain en tiempo real' in response.text


def test_moderation_event_displays_its_own_anchor(app, data, monkeypatch):
    from app.services.traceability import moderation_hash
    monkeypatch.setenv('TRACEABILITY_PSEUDONYM_SECRET', 'a' * 32)
    event = {'id_evento':3, 'id_resena':7, 'id_actor':2, 'accion':'ocultar', 'motivo':'spam',
             'detalle':'Publicidad repetida', 'creado_en':'2026-12-02', 'ancla_estado':'pendiente', 'ancla_transaccion':None}
    event['ancla_hash'] = moderation_hash(event)
    monkeypatch.setattr('app.repositories.resena_seguimiento.ReviewTracking.detail', lambda _: {
        'id_resena':7, 'restaurante':'QA', 'calificacion':1, 'comentario':'Crítica', 'visibilidad':'oculta', 'pedido_registrado':False})
    monkeypatch.setattr('app.repositories.resena_seguimiento.ReviewTracking.history', lambda _: [event])
    monkeypatch.setattr('app.repositories.resena_seguimiento.ReviewTracking.versions', lambda _: [])
    monkeypatch.setattr('app.repositories.resena_seguimiento.ReviewTracking.anchors', lambda _: [])
    data[0]['rol'] = 'admin'; client = app.test_client(); sign_in(client)
    response = client.get('/admin/resenas/7')
    assert response.status_code == 200
    assert 'Huella de esta decisión' in response.text
    assert 'Los datos actuales del evento coinciden' in response.text
    assert 'No consta como confirmada en blockchain' in response.text
