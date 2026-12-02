"""Name screening with review signals and explicit publication restrictions."""
import re
import unicodedata

# Whole words only: avoid matching innocent names such as Disputa or Computo.
# These are review signals, never automatic rejection rules.
OFFENSIVE = frozenset("""
    mierda mierdas carajo carajos carajazo carajazos
    puto puta putos putas putazo putazos putada putadas putamadre
    cojudo cojuda cojudos cojudas cojudez cojudeces
    huevon huevona huevones huevonas huevada huevadas huevonada huevonadas
    huevazo huevazos ahuevado ahuevada ahuevados ahuevadas
    webon webona webones webonas weon weona weones weonas
    wevon wevona wevones wevonas webada webadas wevada wevadas
    concha conchas conchudo conchuda conchudos conchudas
    conchesumadre conchasumadre conchetumadre conchatumadre
    ctm csm ctmr hdpt hdp hdps ptm mrda mrd
    pendejo pendeja pendejos pendejas pendejada pendejadas
    cabron cabrona cabrones cabronas cabronazo cabronazos
    cabro cabros cabrazo cabrazos maricon maricones maricona mariconas
    mariconazo mariconazos marica maricas
    joder jodete jodido jodida jodidos jodidas jodanse
    chingar chingada chingado chingadas chingados chingatumadre
    chingon chingona chingones chingonas pinche pinches
    verga vergas vergazo vergazos pinga pingas pingazo pingazos
    pichula pichulas pichulon pichulones polla pollas
    culo culos culero culera culeros culeras culiao culia culiado culiada
    culiados culiadas culear culiar mamon mamona mamones mamonas
    mamaverga mamavergas mamapinga mamapingas chupapinga chupapingas
    chupapolla chupapollas lameculos chupaculo chupaculos
    gil giles gilipollas boludo boluda boludos boludas pelotudo pelotuda pelotudos pelotudas
    imbecil imbeciles idiota idiotas estupido estupida estupidos estupidas
    bastardo bastarda bastardos bastardas malparido malparida malparidos malparidas
    hijueputa hijueputas hijoputa hijoputas gonorrea
    fuck fucking fucked fucker fuckers motherfucker motherfuckers
    shit shitty bullshit asshole assholes arsehole arseholes
    bitch bitches bastard bastards cunt cunts dick dicks dickhead dickheads
    pussy pussies wanker wankers
""".split())
OFFENSIVE_PHRASES = (
    ('hijo', 'de', 'puta'), ('hija', 'de', 'puta'),
    ('hijos', 'de', 'puta'), ('hijas', 'de', 'puta'),
    ('concha', 'de', 'tu', 'madre'), ('concha', 'de', 'su', 'madre'),
    ('chinga', 'tu', 'madre'), ('chinga', 'a', 'tu', 'madre'),
)
OTHER_BUSINESS = frozenset("ferreteria ferretera ferretero construccion constructora inmobiliaria inmobiliario automotriz mecanica farmacia drogueria funeraria notaria abogados contadores martillo martillos tornillo tornillos taladro taladros alicate alicates destornillador destornilladores".split())

# Avoid ambiguous food terms such as coca, polvo, hierba, conchas or leche.
DRUGS = frozenset("""
    droga drogas drogadicto drogadicta drogadictos drogadictas
    cocaina cocaine cocainas marihuana marijuana cannabis
    narcotrafico narcotraficante narcotraficantes narco narcos
    heroina heroin metanfetamina metanfetaminas meth mdma lsd
    ketamina ketamine fentanilo fentanyl tusi tussi tusibi
    extasis ecstasy hachis hashish weed ganja porro porros
""".split())
SEXUAL = frozenset("""
    sexo sex sexual sexuales sexy porno porn pornografico pornografica
    pornograficos pornograficas pornografia xxx erotico erotica eroticos eroticas
    erotismo orgia orgias orgasmo orgasmos prostibulo prostibulos
    burdel burdeles prostitucion prostituta prostitutas prostituto prostitutos
    striptease stripper strippers sexshop sexshops onlyfans
    pene penes vagina vaginas vulva vulvas clitoris semen
    masturbacion masturbar masturbate masturbating felacion felaciones
    cunnilingus blowjob blowjobs gangbang hentai bukkake
""".split())
RESTRICTED_PHRASES = (('sex', 'shop'), ('coca', 'ina'), ('coca', 'rosa'),
                      ('pasta', 'basica'), ('cristal', 'meth'))


def contains_phrase(tokens, phrases):
    return any(tuple(tokens[start:start + len(phrase)]) == phrase
               for phrase in phrases
               for start in range(len(tokens) - len(phrase) + 1))


def analyze_restaurant_name(name):
    raw = str(name or '').strip()
    normalized = ''.join(c for c in unicodedata.normalize('NFKD', raw.casefold()) if not unicodedata.combining(c))
    normalized = ''.join(c for c in normalized if unicodedata.category(c) != 'Cf')
    tokens = re.findall(r'[a-z]+', normalized.translate(str.maketrans({'0':'o','1':'i','3':'e','4':'a','5':'s','7':'t','@':'a','$':'s'})))
    words = set(tokens)
    # Detect letters separated to evade screening, without joining ordinary words.
    letter_runs = re.findall(r"(?<![a-z])(?:[a-z][\s.\-_*]+){2,}[a-z](?![a-z])", normalized)
    words.update(re.sub(r'[^a-z]', '', run) for run in letter_runs)
    reasons = []
    blocked = False
    if not raw or not any(c.isalpha() for c in raw):
        reasons.append('El nombre está vacío o no contiene letras; verifica el nombre comercial.')
    has_offensive_phrase = any(
        tuple(tokens[start:start + len(phrase)]) == phrase
        for phrase in OFFENSIVE_PHRASES
        for start in range(len(tokens) - len(phrase) + 1)
    )
    if words & OFFENSIVE or has_offensive_phrase:
        reasons.append('Posible lenguaje ofensivo o vulgar. Revisa el contexto del nombre comercial.')
    if words & DRUGS or contains_phrase(tokens, RESTRICTED_PHRASES[1:]):
        blocked = True
        reasons.append('Nombre no permitido: referencia a drogas. Solicita cambiar el nombre antes de publicar.')
    if words & SEXUAL or contains_phrase(tokens, RESTRICTED_PHRASES[:1]):
        blocked = True
        reasons.append('Nombre no permitido: contenido sexual explícito o para adultos. Solicita cambiar el nombre antes de publicar.')
    if words & OTHER_BUSINESS:
        reasons.append('El nombre menciona un rubro distinto al gastronómico. Verifica que el negocio sea un restaurante.')
    return {'flagged': bool(reasons), 'blocked': blocked, 'reasons': reasons}
