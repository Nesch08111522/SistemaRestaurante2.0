from tests.test_qa_regression import app, data


def _jpeg() -> bytes:
    return b"\xff\xd8\xff" + b"scan-test"


def test_smartscan_page_is_public(app, data):
    response = app.test_client().get("/scan")
    assert response.status_code == 200
    assert "SmartScan" in response.text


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
