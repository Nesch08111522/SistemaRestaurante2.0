from tests.test_qa_regression import app, data


def _jpeg() -> bytes:
    return b"\xff\xd8\xff" + b"scan-test"


def test_smartscan_page_is_public(app, data):
    response = app.test_client().get("/scan")
    assert response.status_code == 200
    assert "SmartScan" in response.text


def test_smartscan_is_linked_from_home_and_user_sidebar(app, data):
    client = app.test_client()
    assert 'href="/scan"' in client.get("/").text
    with client.session_transaction() as session:
        session["user_id"] = 1
        session["user"] = {"id": 1, "role": "diner"}
    workspace = client.get("/auth/inicio")
    assert 'href="/auth/smartscan"' in workspace.text
    assert "SmartScan" in workspace.text


def test_smartscan_rejects_invalid_file(app, data):
    from io import BytesIO
    response = app.test_client().post("/scan", data={"photo": (BytesIO(b"not an image"), "dish.txt")})
    assert response.status_code == 400
    assert response.json["success"] is False


def test_smartscan_only_returns_real_available_catalogue(app, data, monkeypatch):
    from io import BytesIO
    from app.repositories.platos import PlatosRepository
    monkeypatch.setattr("app.ai.vision.analyze_dish_photo", lambda **_: {"nombre_sugerido": "Ceviche", "confianza": .9})
    monkeypatch.setattr(PlatosRepository, "list_recomendables", lambda: [
        {"id_plato": 1, "nombre": "Ceviche clásico", "restaurante_nombre": "Mar Real", "precio": 35},
    ])
    response = app.test_client().post("/scan", data={"photo": (BytesIO(_jpeg()), "dish.jpg")})
    assert response.status_code == 200
    assert response.json["total_coincidencias"] == 1
    assert "Mar Real" in response.json["html"]
    assert "inventado" not in response.json["html"]


def test_smartscan_matches_catalogue_description_not_just_dish_name(app, data, monkeypatch):
    from io import BytesIO
    from app.repositories.platos import PlatosRepository
    monkeypatch.setattr("app.ai.vision.analyze_dish_photo", lambda **_: {"nombre_sugerido": "Pescado marinado"})
    monkeypatch.setattr(PlatosRepository, "list_recomendables", lambda: [{
        "id_plato": 2, "nombre": "Especial de la casa", "descripcion": "Pescado fresco marinado con limón", "categoria": "Mariscos",
        "etiquetas": ["mar"], "restaurante_nombre": "Mar Real", "precio": 40,
    }])
    response = app.test_client().post("/scan", data={"photo": (BytesIO(_jpeg()), "dish.jpg")})
    assert response.status_code == 200
    assert response.json["total_coincidencias"] == 1
    assert "Especial de la casa" in response.json["html"]


def test_smartscan_records_only_text_history_for_authenticated_user(app, data, monkeypatch):
    from io import BytesIO
    from app.repositories.platos import PlatosRepository
    recorded = {}
    monkeypatch.setattr("app.ai.vision.analyze_dish_photo", lambda **_: {"nombre_sugerido": "Ceviche"})
    monkeypatch.setattr(PlatosRepository, "list_recomendables", lambda: [])
    monkeypatch.setattr("app.models.search_history.SearchHistoryModel.register_search", lambda *args, **kwargs: recorded.update(args=args, kwargs=kwargs))
    client = app.test_client()
    with client.session_transaction() as session:
        session["user_id"] = 1
        session["user"] = {"id": 1, "role": "diner"}
    assert client.post("/scan", data={"photo": (BytesIO(_jpeg()), "dish.jpg")}).status_code == 200
    assert recorded["kwargs"]["consulta"] == "SmartScan: Ceviche"


def test_smartscan_business_mode_never_publishes(app, data, monkeypatch):
    from io import BytesIO
    from app.repositories.platos import PlatosRepository
    monkeypatch.setattr("app.ai.vision.analyze_dish_photo", lambda **_: {"nombre_sugerido": "Ceviche"})
    monkeypatch.setattr(PlatosRepository, "list_recomendables", lambda: [])
    monkeypatch.setattr("app.models.search_history.SearchHistoryModel.register_search", lambda *args, **kwargs: None)
    client = app.test_client()
    with client.session_transaction() as session:
        session["user_id"] = 1
        session["user"] = {"id": 1, "role": "business_owner"}
    response = client.post("/scan", data={"photo": (BytesIO(_jpeg()), "dish.jpg")})
    assert response.status_code == 200
    assert "no se guardó ni publicó nada" in response.json["html"]


def test_smartscan_admin_insights_require_admin(app, data, monkeypatch):
    from app.repositories.decisiones_ia import DecisionesIARepository
    monkeypatch.setattr(DecisionesIARepository, "summary_by_type", lambda **_: [{"tipo": "dish_from_photo", "estado": "ok", "total": 3}])
    client = app.test_client()
    assert client.get("/admin/api/smartscan/insights").status_code == 401
    with client.session_transaction() as session:
        data[0]["rol"] = "admin"
        session["user_id"] = 1
        session["user"] = {"id": 1, "role": "admin"}
    response = client.get("/admin/api/smartscan/insights")
    assert response.status_code == 200
    assert response.json["metricas"][0]["total"] == 3
    page = client.get("/admin/smartscan")
    assert page.status_code == 200
    assert "Uso de" in page.text


def test_smartscan_provider_degradation_keeps_catalogue_grounded(app, data, monkeypatch):
    from io import BytesIO
    from app.repositories.platos import PlatosRepository
    monkeypatch.setattr("app.ai.vision.analyze_dish_photo", lambda **_: {"nombre_sugerido": "", "degradado": "unavailable"})
    monkeypatch.setattr(PlatosRepository, "list_recomendables", lambda: [{"id_plato": 8, "nombre": "Real", "restaurante_nombre": "Real", "precio": 20}])
    response = app.test_client().post("/scan", data={"photo": (BytesIO(_jpeg()), "dish.jpg")})
    assert response.status_code == 200
    assert response.json["total_coincidencias"] == 0


def test_natural_interpretation_extracts_budget_and_near(app, data, monkeypatch):
    monkeypatch.setattr("app.ai.client._registrar_decision", lambda **_: None)
    response = app.test_client().post("/descubrir/api/ai/interpret", json={"query": "mariscos cerca por menos de 60 soles"})
    assert response.status_code == 200
    filters = response.json["interpretacion"]
    assert "mariscos" in filters["preferencias"]
    assert filters["max_price"] == 60.0
    assert filters["cerca"] is True


def test_natural_interpretation_rejects_invalid_contract(app, data):
    response = app.test_client().post("/descubrir/api/ai/interpret", json={"query": ["no"]})
    assert response.status_code == 400
