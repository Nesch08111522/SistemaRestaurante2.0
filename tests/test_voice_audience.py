import pytest
from tests.test_qa_regression import app, data, sign_in


def test_guest_has_no_voice_or_voice_script(app, data):
    html = app.test_client().get('/').text
    assert 'id="sr-wake"' not in html
    assert 'js/copilot-wake.js' not in html
    assert 'js/copilot-voice.js' not in html


@pytest.mark.parametrize('role', ['diner', 'usuario', 'business_owner', 'empresario', 'business_admin', 'manager', 'admin', 'waiter', 'kitchen', 'cashier'])
def test_voice_only_for_authorized_logged_in_roles(app, data, role):
    data[0]['rol'] = role
    client = app.test_client(); sign_in(client)
    voice_allowed = role in ('diner', 'usuario', 'business_owner', 'empresario', 'business_admin', 'admin')
    home = client.get('/').text
    assert ('id="sr-wake"' in home) == voice_allowed
    assert ('js/copilot-wake.js' in home) == voice_allowed
    if voice_allowed:
        assert 'js/ai-assistant.js' in home, 'Keep the original text assistant alongside voice'
    response = client.get('/copilot')
    assert response.status_code == 200
    html = response.text
    assert ('id="copilot-voice"' in html) == voice_allowed
    assert ('js/copilot-voice.js' in html) == voice_allowed
    assert ('id="copilot-audio-pause"' in html) == voice_allowed
    assert 'id="copilot-message"' in html, 'Text Copilot remains available'
