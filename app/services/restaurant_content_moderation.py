"""Explainable text signals for human review, including already published menus."""
from app.services.restaurant_name_moderation import analyze_restaurant_name
from app.db.repository import shared_transaction
import re
import unicodedata


CONTENT_TERMS = {
    'Herramientas, metales o materiales de construcción': frozenset('''
        herramienta herramientas ferreteria martillo martillos taladro taladros
        tornillo tornillos destornillador destornilladores alicate alicates
        tuerca tuercas perno pernos arandela arandelas serrucho serruchos
        cemento ladrillo ladrillos yeso fierro fierros metal metales
        tuberia tuberias soldadura soldaduras pegamento pegamentos
        lijadora lijadoras amoladora amoladoras broca brocas
    '''.split()),
    'Productos de limpieza o sustancias no alimentarias': frozenset('''
        limpieza detergente detergentes lejia lejias cloro lavandina
        desinfectante desinfectantes desengrasante desengrasantes
        jabon jabones lavavajillas lavaplatos suavizante suavizantes
        limpiador limpiadores limpiavidrios limpiapisos quitamanchas
        escoba escobas trapeador trapeadores recogedor recogedores
        insecticida insecticidas pesticida pesticidas raticida raticidas
        veneno venenos acido muriatico thinner disolvente disolventes
        solvente solventes naftalina ambientador ambientadores
    '''.split()),
    'Otros artículos ajenos a la alimentación': frozenset('''
        laptop laptops celular celulares smartphone smartphones tablet tablets
        televisor televisores audifono audifonos cargador cargadores
        repuesto repuestos neumatico neumaticos lubricante lubricantes
        gasolina diesel motor motores bateria baterias
        pistola pistolas municion municiones rifle rifles arma armas
        dildo dildos ropa calzado zapato zapatos zapatilla zapatillas
        pantalon pantalones camiseta camisetas vestido vestidos
        perfume perfumes cosmetico cosmeticos maquillaje shampoo champu
        medicamento medicamentos paracetamol ibuprofeno antibiotico antibioticos
        mueble muebles sofa sofas colchon colchones juguete juguetes
        cuaderno cuadernos lapicero lapiceros impresora impresoras
    '''.split()),
}
AMBIGUOUS_TERMS = frozenset('''
    clavo clavos llave llaves sierra sierras lima limas alcohol
    esponja esponjas pintura pinturas silicona siliconas aceite aceites
'''.split())
# These specific culinary uses are safe; other signals in the same text still apply.
CULINARY_PHRASES = (
    r'\bclavos?\s+de\s+olor\b',
    r'\baceites?\s+(?:(?:comestibles?|vegetal(?:es)?)|de\s+(?:oliva|girasol|canola|coco|soya|maiz|ajonjoli))\b',
    r'\b(?:sin|con)\s+alcohol\b',
    r'\b(?:jugo|zumo|limonada|refresco|sorbete|helado)\s+de\s+lima\b',
    r'\blima\s+(?:fruta|citrica)\b',
)


def normalized_words(text):
    normalized = ''.join(c for c in unicodedata.normalize('NFKD', str(text or '').casefold())
                         if not unicodedata.combining(c) and unicodedata.category(c) != 'Cf')
    normalized = normalized.translate(str.maketrans({'0': 'o', '1': 'i', '3': 'e', '4': 'a', '5': 's', '7': 't', '@': 'a', '$': 's'}))
    normalized = re.sub(r'[^a-z]+', ' ', normalized).strip()
    return normalized


def analyze_content(text):
    review = analyze_restaurant_name(text)
    reasons = []
    for reason in review['reasons']:
        if 'drogas' in reason:
            reasons.append('Posible venta o promoción de drogas.')
        elif 'sexual' in reason:
            reasons.append('Posible contenido para adultos.')
        elif 'rubro' in reason:
            reasons.append('Posible venta de herramientas u otros productos ajenos a la gastronomía.')
    normalized = normalized_words(text)
    words = set(normalized.split())
    for label, terms in CONTENT_TERMS.items():
        matches = sorted(words & terms)
        if matches:
            reasons.append(f"{label}: {', '.join(matches)}. Requiere revisión humana.")
    ambiguous_text = normalized
    for phrase in CULINARY_PHRASES:
        ambiguous_text = re.sub(phrase, ' ', ambiguous_text)
    matches = sorted(set(ambiguous_text.split()) & AMBIGUOUS_TERMS)
    if matches:
        reasons.append(f"Oferta ambigua: {', '.join(matches)}. Confirma que sea un alimento o bebida y no otro artículo.")
    return reasons


def review_restaurant(restaurant, dishes):
    findings = []
    for field, label in [('descripcion', 'Descripción del restaurante'), ('promocion_texto', 'Promoción'), ('introduccion_menu', 'Presentación de la carta')]:
        text = restaurant.get(field)
        reasons = analyze_content(text)
        if reasons:
            findings.append(dict(source=label, text=text, reasons=reasons))
    for dish in dishes:
        for field, label in [('nombre', 'Nombre'), ('descripcion', 'Descripción'), ('categoria', 'Categoría')]:
            text = dish.get(field)
            reasons = analyze_content(text)
            if reasons:
                findings.append(dict(source=f"Producto #{dish['id_plato']} · {dish.get('nombre', '')} · {label}", text=text, reasons=reasons))
    return findings


def list_content_reviews():
    # Scan all current content, without a LIMIT that could hide older restaurants.
    # Two bulk queries avoid one query per restaurant or product.
    with shared_transaction() as conn, conn.cursor() as cur:
        cur.execute('SELECT * FROM public.restaurantes ORDER BY id_restaurante')
        restaurants = list(cur.fetchall())
        cur.execute('SELECT id_restaurante, id_plato, nombre, descripcion, categoria FROM public.platos ORDER BY id_plato')
        dishes = list(cur.fetchall())
    grouped = {}
    for dish in dishes:
        grouped.setdefault(dish['id_restaurante'], []).append(dish)
    result = []
    for restaurant in restaurants:
        findings = review_restaurant(restaurant, grouped.get(restaurant['id_restaurante'], []))
        if findings or restaurant.get('suspendido') or restaurant.get('rechazado'):
            result.append(dict(restaurant, content_findings=findings))
    result.sort(key=lambda row: (bool(row.get('suspendido') or row.get('rechazado')), row['id_restaurante']))
    return result
