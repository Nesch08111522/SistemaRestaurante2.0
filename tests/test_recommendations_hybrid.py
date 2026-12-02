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


def test_public_search_understands_cuisine_in_restaurant_data(app, data, monkeypatch):
    from app.models.restaurant import RestaurantModel
    monkeypatch.setattr(RestaurantModel, 'list_published', lambda **_: [
        {'id_restaurante': 1, 'nombre': 'La Huaca', 'tipo_cocina': 'Marina y Criolla'},
        {'id_restaurante': 2, 'nombre': 'Dragón', 'tipo_cocina': 'Chifa'},
    ])
    response = app.test_client().get('/descubrir/api/restaurants?q=comida+criolla')
    assert [r['id_restaurante'] for r in response.json['restaurantes']] == [1]


def test_dish_catalogue_outage_is_visible(app, data, monkeypatch):
    def unavailable(**kwargs):
        raise RuntimeError('offline')
    monkeypatch.setattr('app.repositories.platos.PlatosRepository.list_recomendables', unavailable)
    client = app.test_client()
    response = client.get('/descubrir/api/restaurants?q=restaurante')
    assert response.status_code == 200
    assert response.json['catalogo_platos_disponible'] is False
    assert client.get('/descubrir/api/restaurants?max_price=30').status_code == 503


def test_criolla_and_named_dish_recommendations_are_grounded():
    catalog = [
        {'id': 1, 'nombre': 'Papa a la huancaína', 'precio': 18},
        {'id': 2, 'nombre': 'Arroz chaufa', 'precio': 20},
    ]
    assert [p['id'] for p in rank_catalog(catalog=catalog, preferences=['criollo'], restrictions=[], context='comida criolla')] == [1]
    assert [p['id'] for p in rank_catalog(catalog=catalog, preferences=[], restrictions=[], context='quiero papa')] == [1]
    assert rank_catalog(catalog=catalog, preferences=[], restrictions=[], context='quiero hamburguesa') == []


def test_named_dish_requires_specific_terms_even_with_a_cuisine_concept():
    catalog = [
        {'id': 1, 'nombre': 'Papa a la huancaína clásica', 'precio': 18},
        {'id': 2, 'nombre': 'Ají de gallina', 'descripcion': 'Con papa', 'precio': 28},
        {'id': 3, 'nombre': 'Pollo a la brasa', 'precio': 29},
        {'id': 4, 'nombre': 'Arroz chaufa de pollo', 'precio': 23},
    ]
    assert [p['id'] for p in rank_catalog(catalog=catalog, preferences=[], restrictions=[], context='papa a la huancaína')] == [1]
    assert [p['id'] for p in rank_catalog(catalog=catalog, preferences=['pollo'], restrictions=[], context='pollo a la brasa')] == [3]


def test_cheap_drinks_prioritize_lower_actual_price():
    rows = rank_catalog(catalog=[
        {'id': 1, 'nombre': 'Jugo', 'categoria': 'Bebida', 'precio': 12},
        {'id': 2, 'nombre': 'Té', 'categoria': 'Bebida', 'precio': 7},
    ], preferences=['bebida'], restrictions=[], context='bebida barata')
    assert [p['id'] for p in rows] == [2, 1]


def test_provider_cannot_reorder_cheapest_or_invent_a_reason(monkeypatch):
    from app.ai.recommender import recommend
    monkeypatch.setattr('app.ai.recommender.call_json', lambda **_: {'items': [
        {'id': 1, 'razon': 'Promoción inventada'}, {'id': 2, 'razon': 'Promoción inventada'},
    ]})
    result = recommend(id_usuario_actor=0, restricciones=[], preferencias=['bebida'], contexto='bebida barata', catalogo=[
        {'id': 1, 'nombre': 'Jugo', 'categoria': 'Bebida', 'precio': 12},
        {'id': 2, 'nombre': 'Té', 'categoria': 'Bebida', 'precio': 7},
    ])
    assert [item['id'] for item in result['items']] == [2, 1]
    assert all('inventada' not in item['razon'] for item in result['items'])


def test_home_ai_flow_with_csrf_and_real_catalogue(app, data, monkeypatch):
    import re
    app.config['WTF_CSRF_ENABLED'] = True
    monkeypatch.setattr('app.ai.client._registrar_decision', lambda **_: None)
    monkeypatch.setattr('app.services.natural_search.call_json', lambda **_: {})
    monkeypatch.setattr('app.repositories.platos.PlatosRepository.list_recomendables', lambda **_: [
        {'id_plato': 17, 'id_restaurante': 1, 'restaurante_nombre': 'QA restaurante', 'nombre': 'Papa a la huancaína', 'precio': 18},
        {'id_plato': 18, 'id_restaurante': 1, 'restaurante_nombre': 'QA restaurante', 'nombre': 'Arroz chaufa', 'precio': 20},
    ])
    client = app.test_client()
    html = client.get('/').get_data(as_text=True)
    token = re.search(r'<meta name="csrf-token" content="([^"]+)', html).group(1)
    headers = {'X-CSRFToken': token}
    interpretation = client.post('/descubrir/api/ai/interpret', json={'query': 'comida criolla'}, headers=headers)
    assert interpretation.status_code == 200
    recommendation = client.post('/descubrir/api/recommend', json={'contexto': 'comida criolla', **interpretation.json['interpretacion']}, headers=headers)
    assert recommendation.status_code == 200
    assert [item['id'] for item in recommendation.json['recomendacion']['items']] == [17]


def test_recommend_service_filters_apply_to_real_restaurant(app, data, monkeypatch):
    monkeypatch.setattr('app.ai.client._registrar_decision', lambda **_: None)
    monkeypatch.setattr('app.repositories.platos.PlatosRepository.list_recomendables', lambda **_: [
        {'id_plato': 1, 'id_restaurante': 1, 'restaurante_nombre': 'A', 'nombre': 'Ceviche', 'precio': 20, 'modalidad_servicio': 'delivery_only'},
        {'id_plato': 2, 'id_restaurante': 2, 'restaurante_nombre': 'B', 'nombre': 'Ceviche', 'precio': 20, 'modalidad_servicio': 'pickup_only'},
    ])
    client = app.test_client()
    response = client.post('/descubrir/api/recommend', json={'contexto': 'ceviche', 'delivery': True})
    assert response.status_code == 200
    assert [item['id'] for item in response.json['recomendacion']['items']] == [1]
    assert client.post('/descubrir/api/recommend', json={'delivery': 'yes'}).status_code == 400


def test_recommend_never_ignores_allergy_in_context(app, data, monkeypatch):
    monkeypatch.setattr('app.ai.client._registrar_decision', lambda **_: None)
    monkeypatch.setattr('app.repositories.platos.PlatosRepository.list_recomendables', lambda **_: [
        {'id_plato': 1, 'id_restaurante': 1, 'restaurante_nombre': 'A', 'nombre': 'Ensalada', 'precio': 20,
         'restricciones_dieteticas': ['sin mani'], 'ingredientes': ['lechuga'], 'alergenos': []},
        {'id_plato': 2, 'id_restaurante': 1, 'restaurante_nombre': 'A', 'nombre': 'Ensalada', 'precio': 20,
         'restricciones_dieteticas': [], 'ingredientes': ['mani'], 'alergenos': ['mani']},
    ])
    response = app.test_client().post('/descubrir/api/recommend', json={'contexto': 'ensalada, tengo alergia al maní'})
    assert response.status_code == 200
    assert [item['id'] for item in response.json['recomendacion']['items']] == [1]


def test_recommend_enforces_budget_from_text_for_legacy_clients(app, data, monkeypatch):
    monkeypatch.setattr('app.ai.client._registrar_decision', lambda **_: None)
    monkeypatch.setattr('app.repositories.platos.PlatosRepository.list_recomendables', lambda **_: [
        {'id_plato': 1, 'id_restaurante': 1, 'restaurante_nombre': 'A', 'nombre': 'Ensalada', 'precio': 20},
        {'id_plato': 2, 'id_restaurante': 1, 'restaurante_nombre': 'A', 'nombre': 'Ensalada especial', 'precio': 40},
    ])
    response = app.test_client().post('/descubrir/api/recommend', json={'contexto': 'ensalada con 30 soles'})
    assert response.status_code == 200
    assert [item['id'] for item in response.json['recomendacion']['items']] == [1]


def test_shared_intent_keeps_budget_and_safety_terms_without_provider(monkeypatch):
    from app.services.natural_search import extract_deterministic, interpret
    monkeypatch.setattr('app.services.natural_search.call_json', lambda **_: {})
    query = 'Quiero ceviche hasta 30 soles, sin gluten y con delivery'
    expected = extract_deterministic(query)
    actual = interpret(query)
    assert expected['max_price'] == actual['max_price'] == 30.0
    assert expected['delivery'] is actual['delivery'] is True
    assert expected['restricciones'] == actual['restricciones'] == ['sin gluten']


def test_salad_with_chicken_can_be_a_light_dish():
    rows = rank_catalog(catalog=[{'id': 1, 'nombre': 'Ensalada de pollo', 'precio': 20}], preferences=['ligero', 'pollo'], restrictions=[], context='pollo ligero')
    assert [row['id'] for row in rows] == [1]


def test_service_words_do_not_become_dish_names():
    rows = rank_catalog(catalog=[{'id': 1, 'nombre': 'Ensalada', 'precio': 20}], preferences=[], restrictions=[], context='restaurantes abiertos ahora con delivery')
    assert [row['id'] for row in rows] == [1]


def test_natural_price_and_cuisine_queries_match_grounded_catalogue(monkeypatch):
    from app.services.natural_search import interpret
    monkeypatch.setattr('app.services.natural_search.call_json', lambda **_: {})
    catalog = [
        {'id': 1, 'nombre': 'Ceviche', 'descripcion': 'pescado fresco', 'precio': 25, 'restaurante_cocina': 'Marina'},
        {'id': 2, 'nombre': 'Arroz chaufa', 'precio': 24, 'restaurante_cocina': 'Chifa peruano-chino'},
        {'id': 3, 'nombre': 'Limonada', 'categoria': 'Bebida', 'precio': 8, 'restaurante_cocina': 'Chifa'},
    ]
    expected = {'comida marina precios': [1], 'que precios hay': [1, 2, 3], 'comida china': [2, 3], 'quiero algo para tomar': [3]}
    for query, ids in expected.items():
        parsed = interpret(query)
        ranked = rank_catalog(catalog=catalog, preferences=parsed['preferencias'], restrictions=parsed['restricciones'], context=query)
        assert set(row['id'] for row in ranked) == set(ids), query


def test_public_ai_endpoint_handles_free_queries_and_returns_real_dishes(app, data, monkeypatch):
    monkeypatch.setattr('app.ai.client._registrar_decision', lambda **_: None)
    monkeypatch.setattr('app.services.natural_search.call_json', lambda **_: {})
    monkeypatch.setattr('app.ai.recommender.call_json', lambda **_: {'items': []})
    monkeypatch.setattr('app.repositories.platos.PlatosRepository.list_recomendables', lambda **_: [
        {'id_plato': 11, 'id_restaurante': 1, 'restaurante_nombre': 'Mar Azul', 'restaurante_cocina': 'Marina', 'nombre': 'Ceviche', 'descripcion': 'Pescado fresco', 'precio': 25},
        {'id_plato': 12, 'id_restaurante': 2, 'restaurante_nombre': 'Dragón', 'restaurante_cocina': 'Chifa peruano-chino', 'nombre': 'Chaufa', 'precio': 24},
    ])
    client = app.test_client()
    for query, expected in [('comida marina precios', {11}), ('comida china', {12}), ('qué precios hay', {11, 12})]:
        parsed = client.post('/descubrir/api/ai/interpret', json={'query': query}).json['interpretacion']
        result = client.post('/descubrir/api/recommend', json={'contexto': query, **parsed})
        assert result.status_code == 200
        assert {item['id'] for item in result.json['recomendacion']['items']} == expected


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
    assert '/mercado/nuevo?restaurante_id=4&amp;plato_id=17' in response.text
    assert 'Pedir plato' in response.text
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
