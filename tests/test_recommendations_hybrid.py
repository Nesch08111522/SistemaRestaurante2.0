from app.services.recommendations import rank_catalog
from tests.test_qa_regression import app, data


def test_public_restaurant_search_uses_full_catalog_before_filtering(app, data, monkeypatch):
    from app.models.restaurant import RestaurantModel
    received = {}
    rows = [
        {'id_restaurante': n, 'nombre': f'Restaurante {n}', 'estado_publicacion': 'published'}
        for n in range(1, 202)
    ]

    def all_published(**kwargs):
        received.update(kwargs)
        return rows

    monkeypatch.setattr(RestaurantModel, 'list_published', all_published)
    response = app.test_client().get('/descubrir/api/restaurants?q=Restaurante')
    assert response.status_code == 200
    assert received == {'limit': None}
    assert response.json['total'] == 201


def test_recommend_api_accepts_legacy_widget_payload(app, data, monkeypatch):
    from app.repositories.platos import PlatosRepository
    monkeypatch.setattr(PlatosRepository, 'list_recomendables', lambda **_: [{
        'id_plato': 17, 'nombre': 'Chupe de pescado', 'precio': 28, 'id_restaurante': 1,
        'restaurante_nombre': 'QA restaurante', 'categoria': 'Sopas', 'promocion': False,
    }])
    monkeypatch.setattr('app.ai.client._registrar_decision', lambda **_: None)
    response = app.test_client().post('/descubrir/api/recommend', json={
        'query': 'Quiero chupe', 'restrictions': [], 'preferences': ['pescado'],
    })
    assert response.status_code == 200
    assert response.json['success'] is True
    assert response.json['recomendacion']['items'][0]['id'] == 17


def test_recommend_api_rejects_non_object_json(app, data):
    response = app.test_client().post('/descubrir/api/recommend', json=['no es objeto'])
    assert response.status_code == 400


def test_hybrid_rank_uses_favorites_history_promotions_and_distance():
    rows = rank_catalog(
        catalog=[
            {"id": 1, "id_restaurante": 4, "nombre": "Ceviche", "restaurante": "Mar Azul", "precio": 25,
             "restricciones": ["sin gluten"], "calificacion": 4.5, "promocion": True, "latitud": -12.04, "longitud": -77.03},
            {"id": 2, "id_restaurante": 5, "nombre": "Sopa", "restaurante": "Lejos", "precio": 25,
             "restricciones": ["sin gluten"], "calificacion": 4.5, "latitud": -13.04, "longitud": -78.03},
        ], preferences=[], restrictions=["sin gluten"], favorite_restaurant_ids={4},
        search_terms=["ceviche"], origin=(-12.04, -77.03),
    )
    assert rows[0]["id"] == 1
    assert rows[0]["distancia_km"] == 0.0
    assert any("favoritos" in reason for reason in rows[0]["razones_deterministas"])
    assert any("búsquedas anteriores" in reason for reason in rows[0]["razones_deterministas"])


def test_hybrid_rank_keeps_dietary_restrictions_hard():
    rows = rank_catalog(catalog=[{"id": 1, "nombre": "Normal", "precio": 10, "restricciones": []}],
                        preferences=[], restrictions=["vegano"])
    assert rows == []


def test_hybrid_rank_respects_private_feedback():
    catalog = [
        {"id": 1, "nombre": "Me gusta", "precio": 10, "restricciones": []},
        {"id": 2, "nombre": "Descartado", "precio": 10, "restricciones": []},
    ]
    rows = rank_catalog(catalog=catalog, preferences=[], restrictions=[],
                        feedback_by_dish={1: "me_interesa", 2: "no_me_interesa"})
    assert [row["id"] for row in rows] == [1]
    assert any("interés" in reason for reason in rows[0]["razones_deterministas"])


def test_hybrid_rank_uses_free_text_and_individual_dish_budget():
    rows = rank_catalog(
        catalog=[
            {"id": 1, "nombre": "Ensalada fresca", "descripcion": "Opción ligera y saludable", "precio": 24, "restricciones": []},
            {"id": 2, "nombre": "Parrilla", "descripcion": "Plato contundente", "precio": 42, "restricciones": []},
        ], preferences=["ligero"], restrictions=[], max_price=30,
        context="algo ligero no tan caro limite de 30 soles",
    )
    assert [row["id"] for row in rows] == [1]
    assert any("búsqueda" in reason for reason in rows[0]["razones_deterministas"])


def test_light_does_not_confuse_side_salad_with_main_dish():
    rows = rank_catalog(catalog=[
        {"id": 1, "nombre": "Pollo a la brasa", "descripcion": "Con ensalada fresca", "precio": 25},
        {"id": 2, "nombre": "Ensalada de verduras", "descripcion": "Verduras", "precio": 20},
    ], preferences=["ligero"], restrictions=[], context="algo ligero")
    assert [row['id'] for row in rows] == [2]


def test_marine_query_filters_dishes_not_restaurant_name():
    rows = rank_catalog(catalog=[
        {"id": 1, "nombre": "Pollo a la brasa", "restaurante": "Marino Azul", "precio": 22},
        {"id": 2, "nombre": "Ceviche", "descripcion": "Pescado fresco", "precio": 28},
    ], preferences=["mariscos"], restrictions=[], context="marino")
    assert [row['id'] for row in rows] == [2]
    assert rank_catalog(catalog=[{"id": 1, "nombre": "Pollo", "precio": 20}], preferences=[], restrictions=[], context="marino") == []


def test_market_uses_real_catalogue_and_links_to_order(app, data, monkeypatch):
    from app.repositories.platos import PlatosRepository
    monkeypatch.setattr(PlatosRepository, 'list_recomendables', lambda: [{
        'id_plato': 17, 'id_restaurante': 4, 'restaurante_nombre': 'Local real',
        'nombre': 'Plato real', 'precio': 20, 'categoria': 'Principal',
    }])
    response = app.test_client().get('/mercado/')
    assert response.status_code == 200
    assert 'Plato real' in response.text
    assert '/mercado/nuevo?restaurante_id=4' in response.text
    assert 'Casa Marea' not in response.text


def test_public_search_finds_restaurant_from_real_dish(app, data, monkeypatch):
    from app.models.restaurant import RestaurantModel
    from app.repositories.platos import PlatosRepository
    monkeypatch.setattr(RestaurantModel, "list_published", lambda **_: [
        {"id_restaurante": 8, "nombre": "Mar Real", "descripcion": "Carta marina", "estado_publicacion": "published"},
    ])
    monkeypatch.setattr(PlatosRepository, "list_recomendables", lambda: [
        {"id_plato": 80, "id_restaurante": 8, "restaurante_nombre": "Mar Real", "nombre": "Ceviche clásico", "descripcion": "Pescado fresco", "precio": 29, "categoria": "Mariscos", "etiquetas": ["mar"]},
    ])
    response = app.test_client().get("/descubrir/api/restaurants?q=ceviche&max_price=30")
    assert response.status_code == 200
    assert response.json["restaurantes"][0]["nombre"] == "Mar Real"
    assert response.json["platos"][0]["nombre"] == "Ceviche clásico"
