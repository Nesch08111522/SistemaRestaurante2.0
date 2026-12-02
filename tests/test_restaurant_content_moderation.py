from contextlib import contextmanager
from unittest.mock import MagicMock
import pytest
from app.services.restaurant_content_moderation import analyze_content, review_restaurant, list_content_reviews
from tests.test_qa_regression import app, data, sign_in


@pytest.mark.parametrize('text', ['Cocaína', 'C0C41N4', 'Marihuana en brownies', 'Taladro eléctrico', 'Venta de herramientas', 'Celulares nuevos', 'Sex shop'])
def test_suspicious_content(text):
    assert analyze_content(text)


@pytest.mark.parametrize('text', ['Coca Cola', 'Mate de coca', 'Arroz con pollo', 'Conchas a la parmesana', 'Pasta fresca', 'Hierba buena', 'Pollo a la brasa'])
def test_food_not_flagged(text):
    assert not analyze_content(text)


@pytest.mark.parametrize('text', [
    'Clavos', 'Metales', 'Tuercas', 'Pernos', 'Arandelas', 'Brocas', 'Fierros',
    'Detergente', 'Lejía', 'Cloro', 'Jabón líquido', 'Lavavajillas', 'Limpieza',
    'Desinfectante', 'Escobas', 'Trapeadores', 'Insecticida', 'Ácido muriático',
    'Ropa', 'Zapatillas', 'Perfumes', 'Shampoo', 'Paracetamol', 'Cuadernos',
    'Aceite', 'Alcohol', 'Lima', 'Esponja', 'Llaves', 'Pintura', 'Silicona',
    'D3T3RG3NT3', 'LE\u200bJÍA',
])
def test_non_food_and_ambiguous_offers(text):
    assert analyze_content(text)


@pytest.mark.parametrize('text', [
    'Clavo de olor', 'Arroz con clavos de olor', 'Aceite de oliva',
    'Aceite vegetal', 'Aceite de girasol', 'Cerveza sin alcohol',
    'Jugo de lima', 'Helado de lima', 'Pollo acevichado',
])
def test_explicit_culinary_uses(text):
    assert not analyze_content(text)


def test_screenshot_product_and_generic_category_cannot_hide_it():
    findings = review_restaurant({}, [dict(id_plato=9, nombre='Clavos', descripcion='Metales', categoria='Fondo')])
    assert len(findings) == 2
    assert 'Oferta ambigua' in findings[0]['reasons'][0]
    assert 'metales' in findings[1]['reasons'][0]


def test_food_words_do_not_mask_non_food_signals():
    assert analyze_content('Aceite de oliva y lubricantes para motor')
    assert analyze_content('Clavo de olor con detergente')
    findings = review_restaurant({}, [dict(id_plato=9, nombre='Especial del día', descripcion='Lejía', categoria='Fondo')])
    assert len(findings) == 1
    assert findings[0]['text'] == 'Lejía'


def test_evidence_includes_description_and_category():
    findings = review_restaurant({'promocion_texto': 'Venta de taladros'}, [dict(id_plato=4, nombre='Especial', descripcion='Con cannabis', categoria='Herramientas')])
    assert len(findings) == 3
    assert findings[1]['text'] == 'Con cannabis'
    assert 'Producto #4' in findings[1]['source']


def test_scan_finds_published_and_keeps_restrictions(monkeypatch):
    conn = MagicMock()
    cur = conn.cursor.return_value.__enter__.return_value
    cur.fetchall.side_effect = [[dict(id_restaurante=1, estado_publicacion='published'), dict(id_restaurante=2, suspendido=True)], [dict(id_restaurante=1, id_plato=8, nombre='Taladro')]]
    @contextmanager
    def transaction():
        yield conn
    monkeypatch.setattr('app.services.restaurant_content_moderation.shared_transaction', transaction)
    result = list_content_reviews()
    assert [row['id_restaurante'] for row in result] == [1, 2]
    assert result[0]['content_findings']
    assert cur.execute.call_count == 2


@pytest.mark.parametrize('action', ['suspend', 'block', 'review'])
def test_measures_unpublish_and_audit(app, data, monkeypatch, action):
    data[0]['rol'] = 'admin'
    conn = MagicMock()
    conn.cursor.return_value.__enter__.return_value.fetchone.return_value = dict(id_empresa=1, suspendido=True)
    @contextmanager
    def transaction():
        yield conn
    monkeypatch.setattr('app.blueprints.admin.shared_transaction', transaction)
    changes, events = [], []
    monkeypatch.setattr('app.repositories.restaurantes.RestaurantesRepository.update_fields', lambda rid, values: changes.append(values))
    monkeypatch.setattr('app.repositories.auditoria.EventosAuditoriaRepository.record', lambda **kw: events.append(kw))
    with app.test_client() as client:
        sign_in(client)
        response = client.post('/admin/moderaciones/1/medida', data=dict(action=action, reason='Venta de productos no alimentarios'))
    assert response.status_code == 302
    assert changes[0]['estado_publicacion'] == 'unpublished'
    assert changes[0]['suspendido'] == (action == 'suspend')
    assert changes[0]['rechazado'] == (action == 'block')
    assert changes[0]['estado'] == 'pending_review'
    assert events[0]['atributos'][0]['valor_texto'] == 'Venta de productos no alimentarios'


@pytest.mark.parametrize('role,status', [('diner',403), ('admin',400)])
def test_requires_admin_and_reason(app, data, role, status):
    data[0]['rol'] = role
    with app.test_client() as client:
        sign_in(client)
        assert client.post('/admin/moderaciones/1/medida', data=dict(action='block', reason='')).status_code == status


def test_csrf_required(app, data):
    data[0]['rol'] = 'admin'
    app.config['WTF_CSRF_ENABLED'] = True
    with app.test_client() as client:
        sign_in(client)
        assert client.post('/admin/moderaciones/1/medida', data=dict(action='block', reason='Contenido inapropiado')).status_code == 400


def test_published_alert_renders_escaped(app, data, monkeypatch):
    data[0]['rol'] = 'admin'
    monkeypatch.setattr('app.repositories.restaurantes.RestaurantesRepository.list_pending_review', lambda: [])
    restaurant = dict(id_restaurante=1, nombre='Local', estado_publicacion='published', content_findings=[dict(source='Producto #1', text='<script>Taladro</script>', reasons=['Herramientas'])])
    monkeypatch.setattr('app.blueprints.admin.list_content_reviews', lambda: [restaurant])
    with app.test_client() as client:
        sign_in(client)
        response = client.get('/admin/moderaciones')
    assert response.status_code == 200
    assert 'Suspender restaurante' in response.text
    assert 'Bloquear restaurante' in response.text
    assert '&lt;script&gt;Taladro&lt;/script&gt;' in response.text
