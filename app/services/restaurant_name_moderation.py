"""Explainable name screening; signals require human review, not automatic rejection."""
import re
import unicodedata

OFFENSIVE = frozenset("mierda puto puta putas putos carajo cojudo cojuda concha ctm hdpt fuck fucking shit asshole".split())
OTHER_BUSINESS = frozenset("ferreteria ferretera ferretero construccion constructora inmobiliaria inmobiliario automotriz mecanica farmacia drogueria funeraria notaria abogados contadores".split())

def analyze_restaurant_name(name):
    raw = str(name or '').strip()
    normalized = ''.join(c for c in unicodedata.normalize('NFKD', raw.casefold()) if not unicodedata.combining(c))
    normalized = ''.join(c for c in normalized if unicodedata.category(c) != 'Cf')
    words = set(re.findall(r'[a-z]+', normalized.translate(str.maketrans({'0':'o','1':'i','3':'e','4':'a','5':'s','7':'t','@':'a','$':'s'}))))
    reasons = []
    if not raw or not any(c.isalpha() for c in raw):
        reasons.append('El nombre está vacío o no contiene letras; verifica el nombre comercial.')
    if words & OFFENSIVE:
        reasons.append('Posible lenguaje ofensivo o vulgar. Revisa el contexto del nombre comercial.')
    if words & OTHER_BUSINESS:
        reasons.append('El nombre menciona un rubro distinto al gastronómico. Verifica que el negocio sea un restaurante.')
    return {'flagged': bool(reasons), 'reasons': reasons}
