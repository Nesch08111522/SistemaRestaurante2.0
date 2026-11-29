from tests.test_qa_regression import app, data, sign_in


def test_logout_notice_is_styled_and_assistant_is_preserved(app, data):
    client = app.test_client(); sign_in(client)
    response = client.post('/auth/logout', follow_redirects=True)
    assert response.status_code == 200
    html = response.text
    assert '¡Hasta pronto!' in html and 'Sesión cerrada.' in html
    assert 'sr-notice--success' in html and 'Cerrar notificación' in html
    assert 'css/flash-notices.css' in html and 'js/flash-notices.js' in html
    assert 'js/ai-assistant.js' in html
    assert 'id="sr-wake"' not in html
    assert '¡Hasta pronto!' not in client.get('/').text


def test_error_messages_remain_escaped(app, data):
    client = app.test_client()
    with client.session_transaction() as session:
        session['_flashes'] = [('error', '<script>alert(1)</script>')]
    html = client.get('/').text
    assert 'role="alert"' in html
    assert '&lt;script&gt;alert(1)&lt;/script&gt;' in html
    assert '<script>alert(1)</script>' not in html
