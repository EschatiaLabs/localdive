"""Take "the Back button in the top left corner" apart and match it to the controls of a window."""

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from functools import cache

from localdive.a11y.types import Element
from localdive.grounding import clean_target
from localdive.perception.windows import Window

# What people call a control, in text without accents, and the roles that fit first.
KINDS = {
    "button": (
        "زر|الزر|बटन|বাটন|বাটনে|বোতাম|বোতামে|kitufe|button|btn|key|dugmesi|dugme|butonu|buton"
        "|tusu|tus|schaltflache|knopf|taste|boton|bouton|pulsante|bottone|tasto|botao|tecla"
    ),
    "link": (
        "رابط|الرابط|लिंक|লিংক|লিঙ্ক|kiungo|link|hyperlink|linki|baglantisi|baglanti|verknupfung"
        "|enlace|vinculo|lien|collegamento"
    ),
    "menuitem": (
        "मेनू|मेन्यू|মেনু|মেন্যু|menyu|menu (?:item|entry|option)|menu|menusu|menupunkt|menueintrag"
        "|menu ogesi|elemento del menu"
    ),
    "tab": (
        "टैब|ট্যাব|ট্যাবে|kichupo|tab|sekmesi|sekme|registerkarte|reiter|pestana|onglet|scheda"
        "|aba|guia"
    ),
    "checkbox": (
        "चेकबॉक्स|चेक बॉक्स|চেকবক্স|kisanduku cha tiki|check ?box|tick ?box|onay kutusu|kutucugu"
        "|kutusu|kontrollkastchen|kastchen|casilla(?: de verificacion)?|case(?: a cocher)?"
        "|casella(?: di controllo)?|caixa(?: de selecao)?"
    ),
    "radio": (
        "radio button|radio|option|secenegi|secenek|optionsfeld|opcion|opzione|opcao|setting"
    ),
    "switch": (
        "स्विच|সুইচ|swichi|toggle switch|toggle|switch|anahtari|anahtar|schalter|interruptor"
        "|interrupteur|interruttore"
    ),
    "textbox": (
        "बॉक्स|फ़ील्ड|फील्ड|বক্স|বক্সে|ফিল্ড|ফিল্ডে|kisanduku|sehemu ya maandishi|upau"
        "|(?:text |input )?field|(?:text|input|edit) ?(?:box|bar|area)|input|bar"
        "|editor|textbox|alani|alan|metin kutusu|cubugu|feld|textfeld|eingabefeld|leiste"
        "|campo(?: de texto| di testo)?|cuadro(?: de texto)?|barra|champ|zone de texte|barre"
        "|casella di testo|caixa de texto|document|belgesi"
    ),
    "combobox": (
        "(?:drop ?down|drop-down|combo ?box|select)(?: (?:list|menu|box))?|picker|selector"
        "|acilir liste|acilir listesi|auswahlliste|lista desplegable|desplegable"
        "|liste deroulante|menu a tendina|lista suspensa"
    ),
    "slider": (
        "slider|kaydiricisi|kaydirici|surgusu|schieberegler|regler|control deslizante"
        "|deslizador|curseur|cursore|controle deslizante"
    ),
    "listitem": (
        "(?:list )?item|entry|row|file|folder|result|ogesi|oge|satiri|dosyasi|klasoru|eintrag"
        "|zeile|datei|ordner|elemento|fila|archivo|carpeta|element|ligne|fichier|dossier|riga"
        "|cartella|linha|arquivo|pasta"
    ),
    "image": (
        "icon|image|picture|logo|simgesi|simge|ikonu|ikon|resmi|symbol|bild|icono|imagen|icone"
        "|icona|immagine|imagem"
    ),
    "page": (
        "पेज|पृष्ठ|পেজ|পৃষ্ঠা|ukurasa|page|screen|view|panel|pane|section|sayfasi|sayfa|ekrani"
        "|ekran|bolumu|seite|ansicht|bereich|abschnitt|pagina|pantalla|seccion|ecran|schermata"
        "|sezione|tela|secao"
    ),
    "list": (
        "लिस्ट|सूची|লিস্ট|তালিকা|orodha|list|table|grid|listesi|liste|tabelle|lista|tabla|tableau"
        "|tabella|tabela"
    ),
    "window": (
        "विंडो|উইন্ডো|dirisha|window|dialog|penceresi|pencere|fenster|ventana|fenetre|finestra"
        "|janela"
    ),
    "app": (
        "ऐप|एप|অ্যাপ|programu|app|application|program|uygulamasi|uygulama|programi|anwendung"
        "|programm|aplicacion|programa|appli|programme|logiciel|applicazione|programma|aplicativo"
        "|aplicacao"
    ),
    "box": "box",
}
ROLES = {
    "button": {"button", "switch"},
    "link": {"link"},
    "menuitem": {"menuitem"},
    "tab": {"tab"},
    "checkbox": {"checkbox", "switch", "radio"},
    "radio": {"radio", "checkbox", "switch", "listitem"},
    "switch": {"switch", "checkbox", "radio"},
    "textbox": {"textbox", "combobox"},
    "combobox": {"combobox"},
    "slider": {"slider"},
    "listitem": {"listitem", "treeitem"},
    "box": {"checkbox", "textbox", "combobox", "switch"},
}
CONTROLS = {
    "button",
    "link",
    "menuitem",
    "tab",
    "checkbox",
    "radio",
    "switch",
    "textbox",
    "combobox",
    "listitem",
    "treeitem",
    "slider",
}
STATES = {"checkbox", "radio", "switch"}

# The same control has another name in an app in another language. One line for each control.
_SAME = """
back, رجوع, वापस, पीछे, পেছনে, পিছনে, nyuma, go back, geri, zuruck, atras, volver, retour,
  precedent, indietro, voltar
forward, आगे, সামনে, mbele, ileri, vorwarts, adelante, suivant, avanti, avancar
next, التالي, अगला, পরবর্তী, পরের, ijayo, sonraki, weiter, siguiente, suivante, successivo,
  proximo, seguinte
settings, الإعدادات, إعدادات, सेटिंग, सेटिंग्स, সেটিংস, mipangilio, preferences, ayarlar,
  tercihler, einstellungen, ajustes, configuracion, parametres, reglages, impostazioni,
  configuracoes, definicoes
appearance, المظهر, दिखावट, रूप, চেহারা, mwonekano, gorunum, darstellung, erscheinungsbild,
  apariencia, apparence, aspetto, aparencia
dark mode, الوضع الداكن, डार्क मोड, ডার্ক মোড, hali ya giza, dark theme, koyu mod, koyu tema,
  karanlik mod, karanlik tema, gece modu, dunkelmodus, dunkler modus, dunkles design, modo oscuro,
  tema oscuro, mode sombre, theme sombre, modalita scura, tema scuro, modo escuro, tema escuro
search, بحث, البحث, खोजें, खोज, सर्च, অনুসন্ধান, সার্চ, tafuta, find, ara, arama, suche, suchen,
  buscar, busqueda, rechercher, recherche, cerca, ricerca, pesquisar, pesquisa, procurar
save, حفظ, सेव, सहेजें, সেভ, সংরক্ষণ, hifadhi, kaydet, speichern, guardar, enregistrer,
  sauvegarder, salva, salvar
cancel, إلغاء, रद्द, रद्द करें, বাতিল, ghairi, iptal, vazgec, abbrechen, cancelar, annuler,
  annulla
delete, हटाएँ, हटाएं, मिटाएँ, মুছুন, futa, sil, loschen, eliminar, borrar, supprimer, elimina,
  excluir, apagar
send, भेजें, পাঠান, tuma, gonder, senden, enviar, envoyer, invia
close, बंद, बंद करें, বন্ধ, funga, kapat, schliessen, cerrar, fermer, chiudi, fechar
yes, हाँ, हां, হ্যাঁ, ndiyo, evet, ja, si, oui, sim
no, नहीं, না, hapana, hayir, nein, non, nao
file, dosya, datei, archivo, fichier, arquivo, ficheiro
edit, duzen, duzenle, bearbeiten, editar, modifier, modifica, edition
view, gorunum menusu, ansicht, ver, affichage, visualizza, exibir
help, मदद, सहायता, সাহায্য, msaada, yardim, hilfe, ayuda, aide, aiuto, ajuda
home, home page, ana sayfa, startseite, inicio, accueil, pagina iniziale
open, खोलें, খোলো, খুলুন, fungua, ac, offnen, abrir, ouvrir, apri
add, ekle, hinzufugen, anadir, agregar, ajouter, aggiungi, adicionar
new, yeni, neu, nuevo, nouveau, nuovo, novo
volume, वॉल्यूम, ভলিউম, sauti, ses duzeyi, ses, lautstarke, volumen
language, भाषा, ভাষা, lugha, dil, sprache, idioma, langue, lingua
notifications, सूचनाएँ, नोटिफ़िकेशन, বিজ্ঞপ্তি, arifa, bildirimler, benachrichtigungen,
  notificaciones, notifiche, notificacoes
share, शेयर, শেয়ার, shiriki, paylas, teilen, compartir, partager, condividi, compartilhar
sign in, log in, login, oturum ac, giris yap, anmelden, einloggen, iniciar sesion, se connecter,
  connexion, accedi, entrar
sign out, log out, logout, oturumu kapat, cikis yap, abmelden, ausloggen, cerrar sesion,
  se deconnecter, deconnexion, esci, sair
"""
SAME = {
    name: f"#{index}"
    for index, line in enumerate(re.split(r"\n(?! )", _SAME.strip()))
    for name in re.split(r",\s+", line)
}
SEARCH = SAME["search"]
BACK = SAME["back"]
FORWARD = SAME["forward"]

_NUMBERS = {
    word: number
    for number, word in enumerate(
        ("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten")
    )
}
_SIGNS = {
    "+": "plus",
    "-": "minus",
    "−": "minus",
    "–": "minus",
    "×": "times",
    "*": "times",
    "÷": "divide",
    "/": "divide",
    "=": "equals",
    "%": "percent",
    "√": "square root",
    "⌫": "backspace",
}
_SIGN_NAMES = {
    "equal": "equals",
    "add": "plus",
    "subtract": "minus",
    "multiply": "times",
    "division": "divide",
    "divided by": "divide",
    "arti": "plus",
    "eksi": "minus",
    "carpi": "times",
    "bolu": "divide",
    "esittir": "equals",
}
_ORDINALS = {
    "first": 1,
    "1st": 1,
    "second": 2,
    "2nd": 2,
    "third": 3,
    "3rd": 3,
    "fourth": 4,
    "4th": 4,
    "fifth": 5,
    "5th": 5,
    "last": -1,
    "bottom": -1,
    "top": 1,
    "ilk": 1,
    "birinci": 1,
    "ikinci": 2,
    "ucuncu": 3,
    "son": -1,
    "erste": 1,
    "ersten": 1,
    "zweite": 2,
    "zweiten": 2,
    "dritte": 3,
    "dritten": 3,
    "letzte": -1,
    "letzten": -1,
}
_LOOKS = re.compile(
    r"^(?:(?:small|big|large|little|tiny|red|green|blue|yellow|orange|purple|black|white|gr[ae]y"
    r"|dark|light|round|highlighted|kirmizi|yesil|mavi|sari|buyuk|kucuk|rote|grune|blaue|grosse"
    r"|kleine)[nrs]? )+(?=\S)"
)
_PLACE = re.compile(
    r" (?:(?:that is |which is |located |found |shown )?(?:in|on|at|from|inside|within|under"
    r"|underneath|below|above|beside|near|by|next to|close to|of|for"
    r"|to the (?:left|right) of|(?:left|right) of|with)"
    r"|im|in der|auf|unter|uber|neben|en|de|del|bajo|sobre|junto a|dans|sous|sur|nel|nella"
    r"|sotto|sopra|accanto a|no|na|abaixo|acima|ao lado) "
)
_ARTICLE = re.compile(
    r"^(?:the|an?|der|die|das|dem|den|la|le|el|il|lo|los|las|les|os?|as)\s+(?=\S)", re.IGNORECASE
)
_SIDES = {
    "left": "left|sol|soldaki|links|linke|linken|izquierda|gauche|sinistra|esquerda",
    "right": "right|sag|sagdaki|rechts|rechte|rechten|derecha|droite|destra|direita",
    "top": "top|upper|above|ust|ustteki|oben|obere|oberen|arriba|superior|haut|alto|cima|topo",
    "bottom": "bottom|lower|below|alttaki|unten|untere|unteren|abajo|inferior|bas|basso|baixo",
    "": (
        "the|a|of|in|on|at|to|very|corner|side|part|half|end|edge|page|window|screen|kosesi|kose"
        "|kosedeki|ecke|seite|rand|fenster|esquina|lado|parte|coin|angolo|lato|canto|del|de|la|da"
    ),
}
# Plain words for an app, and what the programs that do the job call themselves.
_APPS = {
    "calculator|calc|hesap makinesi|rechner|taschenrechner|calculadora|calculatrice|calcolatrice": (
        "calculator|calc|rechner|hesap makinesi|gnome-calculator|kcalc|galculator|mate-calc"
        "|qalculate|calculadora|calculatrice|calcolatrice"
    ),
    "(?:text )?editor|notepad|metin duzenleyici(?:si)?|not defteri|texteditor|editor de texto"
    "|bloc de notas|editeur(?: de texte)?|bloc-notes|editor di testo|blocco note|bloco de notas": (
        "editor|notepad|textedit|gedit|text|mousepad|kate|kwrite|featherpad|pluma|xed|leafpad"
        "|not defteri"
    ),
    "(?:(?:web|internet) ?)?browser|(?:internet )?tarayici(?:si)?|navegador|navigateur": (
        "firefox|chrome|chromium|edge|safari|brave|opera|vivaldi|epiphany|librewolf"
    ),
    "files|file (?:manager|explorer)|explorer|finder|dosyalar|dosya (?:yoneticisi|gezgini)"
    "|dateien|dateimanager|archivos|fichiers|arquivos": (
        "files|finder|explorer|nautilus|dolphin|thunar|nemo|caja|pcmanfm|explorador|dosya gezgini"
    ),
    "terminal|console|konsole|command (?:line|prompt)|shell|eingabeaufforderung|komut istemi": (
        "terminal|konsole|console|xterm|alacritty|kitty|wezterm|ghostty|iterm2|powershell|cmd"
        "|tilix|terminator"
    ),
    "e?-?mail(?: app| client| program)?|mail|posta|e-posta|correo|courriel|posta elettronica": (
        "mail|outlook|thunderbird|geary|evolution|kmail|gmail"
    ),
}
_LABEL = re.compile(
    r"^(?:called|named|labell?ed|titled|saying|that says|with the (?:text|label|name|title)"
    r"|namens|mit der aufschrift|llamad[oa]|nomme|chiamat[oa]|chamad[oa]|adli|isimli)\s+"
)
_NUMBER_NOUN = re.compile(
    r"^(?:number|digit|letter|nummer|ziffer|numero|chiffre|rakam|sayi) (?=\S+$)"
)


def fold(text: str) -> str:
    """Lower case without accents, with exactly one character for each character of the text."""
    plain = []
    for char in text:
        # Phones and macOS write a curly apostrophe: "Ayarlar’ı aç" is "Ayarlar'ı aç".
        base = "i" if char in "ıİ" else "'" if char == "’" else char
        if base < "\u0250" or "\u1e00" <= base < "\u1f00":
            # Only Latin letters. Taking a Korean syllable apart would make "delete" a "photo".
            base = unicodedata.normalize("NFD", base)[0]
        plain.append((base.lower() or base)[0])
    return "".join(plain)


@dataclass(frozen=True)
class Reading:
    """One way to understand a description: what the control is called and how to tell it apart."""

    name: str
    kind: str = ""
    ordinal: int = 0
    place: str = ""


def clean(description: str) -> str:
    """Drop the coordinates that language models like to add: the eyes look for what is there."""
    return clean_target(unicodedata.normalize("NFC", description)).strip(" ,.;:") or description


@cache
def _kinds() -> tuple[tuple[str, re.Pattern[str], re.Pattern[str]], ...]:
    link = r"(?:(?:de|del|di|do|da|du|von|for|of|cha) )?"
    patterns = [
        (kind, re.compile(rf"(?:^| )(?:{words})$"), re.compile(rf"^(?:{words}) {link}(?=\S)"))
        for kind, words in KINDS.items()
    ]
    return tuple(patterns)


def split_kind(text: str) -> tuple[str, str]:
    """"Back button" is called Back and is a button. The second value is empty without a kind."""
    plain = fold(text)
    best = (text, "")
    for kind, last, first in _kinds():
        if found := last.search(plain):
            name = text[: found.start()].strip()
        elif found := first.match(plain):
            name = text[found.end() :].strip()
            if label := _LABEL.match(fold(name)):
                name = name[label.end() :]
        else:
            continue
        # The longest noun wins: a "search box" is a text box and no check box.
        if len(name) < len(best[0]):
            best = (name, kind)
    return best


def readings(description: str) -> list[Reading]:
    """Every way to read a description, the most literal one first."""
    text = re.sub(r"^(?:the|an?) (?=\S)", "", clean(description), flags=re.IGNORECASE)
    cuts = [len(text), *(found.start() for found in reversed(list(_PLACE.finditer(fold(text)))))]
    found: list[Reading] = [Reading(text)]
    for cut in cuts:
        head, place = text[:cut].strip(), text[cut:].strip()
        if not head:
            continue
        name, kind = split_kind(head)
        ordinal = 0
        first, _, rest = name.partition(" ")
        if fold(first) in _ORDINALS and (rest or kind):
            ordinal, name = _ORDINALS[fold(first)], rest
        found.append(Reading(name, kind, ordinal, place))
        plain = fold(name)
        for pattern in (_NUMBER_NOUN, _LOOKS):
            if short := pattern.match(plain):
                found.append(Reading(name[short.end() :], kind, ordinal, place))
    return list(dict.fromkeys(found))


#: Words that join a kind word to what it holds, as in "the list of districts".
_OF = {"of", "de", "del", "di", "do", "da", "du", "von", "cha"}


def ends_with_kind(description: str) -> bool:
    """Whether a kind word closes the description, maybe before a place, as in "the Save button"
    or "the second Edit link in the toolbar". A number alone, as in "the second largest city", or a
    kind word that opens a name, as in "the box office" or "the list of districts", does not count.
    """
    text = clean(description)
    for reading in readings(description):
        # A nameless kind before "of" opens a noun phrase ("the list of districts"); a named one
        # is a control in a place ("the Save button of the form").
        if not reading.kind or (not reading.name and fold(reading.place).partition(" ")[0] in _OF):
            continue
        head = text[: len(text) - len(reading.place)] if reading.place else text
        if any(last.search(fold(head).rstrip()) for _, last, _ in _kinds()):
            return True
    return False


def place_of(reading: Reading) -> str:
    """What the place words name: "toolbar" for "in the toolbar"."""
    link = _PLACE.match(f" {fold(reading.place)}")
    return _ARTICLE.sub("", reading.place[link.end() - 1 :] if link else reading.place)


def sides(place: str) -> set[str]:
    """The sides in "top left corner of the window". Empty for a place that names something."""
    found = {
        next((side for side, names in _SIDES.items() if word in names.split("|")), None)
        for word in normal(place).split()
    }
    return set() if None in found else {side for side in found if side}


def window_named(name: str, windows: Iterable[Window]) -> Window | None:
    """The front window with this title or of this app. "The calculator" is any calculator."""
    name = _ARTICLE.sub("", name)
    short, kind = split_kind(name)
    wanted = normal(short if short and kind in {"app", "window"} else name)
    programs = next((apps for words, apps in _APPS.items() if re.fullmatch(words, wanted)), "")
    # "The page" and "the window" name no window.
    listed = [w for w in windows if not w.own and wanted not in _SIDES[""].split("|")]

    def exactly(window: Window) -> bool:
        return any(same_name(part, wanted) for part in (window.app, *_parts(window.title)))

    def partly(window: Window) -> bool:
        # A title ends with the name of the app: "notes.txt - Text Editor".
        app = f"{normal(window.app)} {normal(_parts(window.title)[-1])}"
        if programs:
            return bool(re.search(rf"(?<!\w)(?:{programs})(?!\w)", app))
        return len(wanted) > 2 and set(wanted.split()) <= set(re.findall(r"\w+", app))

    return next((w for test in (exactly, partly) for w in listed if test(w)), None)


def _parts(title: str) -> list[str]:
    return [title, *re.split(r" [-\u2013\u2014|] |: ", title)]


@cache
def normal(name: str) -> str:
    """The form in which two names are compared."""
    plain = fold(name).split("\t")[0].strip()
    if plain in _SIGNS:
        return _SIGNS[plain]
    plain = re.sub(r"\s*\(?(?:ctrl|alt|shift|cmd|strg)\+\S+\)?$", "", plain)
    plain = re.sub(r"(?:\.\.\.|…|:|\*)+$", "", plain)
    plain = re.sub(r"^[&_](?=\w)|(?<=\w)&(?=\w)", "", plain)
    plain = " ".join(
        re.findall(r"[\w\u0900-\u0963\u0966-\u097f\u0980-\u09ff.+@'%#€$-]+", plain)
    ).strip(" .'-")
    plain = _SIGN_NAMES.get(plain, plain)
    if plain in _NUMBERS:
        return str(_NUMBERS[plain])
    return plain


def same_name(first: str, second: str) -> bool:
    a, b = normal(first), normal(second)
    return bool(a) and (a == b or SAME.get(a, a) == SAME.get(b, b))


def _fits(element: Element, kind: str) -> bool:
    return kind not in ROLES or element.role in ROLES[kind]


def _prefer(elements: Iterable[Element], kind: str) -> list[Element]:
    """Controls of the named kind if there are any, then other controls, then plain text."""
    found = list(elements)
    for wanted in (
        [element for element in found if kind in ROLES and _fits(element, kind)],
        [element for element in found if element.role in CONTROLS],
    ):
        if wanted:
            return wanted
    return found


def exact(reading: Reading, elements: Iterable[Element]) -> list[Element]:
    """Every control with exactly this name. Without a name every control of the named kind."""
    if not reading.name:
        return [e for e in elements if reading.kind in ROLES and _fits(e, reading.kind)]
    return _prefer((e for e in elements if same_name(e.name, reading.name)), reading.kind)


def _distance(a: str, b: str) -> int:
    row = list(range(len(b) + 1))
    for i, char in enumerate(a, 1):
        last, row[0] = row[0], i
        for j, other in enumerate(b, 1):
            last, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, last + (char != other))
    return row[-1]


def likeness(name: str, other: str) -> float:
    """How close two names are, from 0 to 1. Different numbers are different things."""
    a, b = normal(name), normal(other)
    if not a or not b or re.findall(r"\d+", a) != re.findall(r"\d+", b):
        return 0.0
    if a == b:
        return 1.0
    typos = _distance(a, b)
    if typos <= min(len(a), len(b)) // 5:
        return 0.95 - 0.05 * typos
    words, others = set(a.split()), set(b.split())
    if words < others or others < words:
        return 0.5 + 0.4 * min(len(a), len(b)) / max(len(a), len(b))
    return 0.4 * len(words & others) / len(words | others)


def close(description: str, elements: Iterable[Element]) -> list[Element]:
    """Controls with nearly the name: a typing error, or one word more or less."""
    best: list[Element] = []
    score = 0.6
    for reading in readings(description):
        if not reading.name:
            continue
        for element in elements:
            if element.role not in CONTROLS:
                continue
            value = likeness(reading.name, element.name) + 0.02 * _fits(element, reading.kind)
            if value > score + 0.01:
                best, score = [element], value
            elif best and value > score - 0.01 and element not in best:
                best.append(element)
    return best


def called(description: str, element: Element) -> bool:
    """Whether the description uses the name of this control, or nearly that name."""
    return any(exact(reading, [element]) for reading in readings(description)) or bool(
        close(description, [element])
    )


def nearest_names(description: str, elements: Iterable[Element], limit: int = 5) -> list[str]:
    """The names to show when nothing was found, the closest ones first."""
    text = clean(description)
    wanted = split_kind(text)[0] or text
    names = {e.name: None for e in elements if e.name and e.role in CONTROLS}
    shared = {name: likeness(wanted, name) + 0.2 * _overlap(wanted, name) for name in names}
    return sorted(shared, key=lambda name: -shared[name])[:limit]


def _overlap(a: str, b: str) -> float:
    """The share of letter pairs that two names have in common."""
    pairs = [{text[i : i + 2] for i in range(len(text) - 1)} for text in (normal(a), normal(b))]
    return len(pairs[0] & pairs[1]) / max(1, len(pairs[0] | pairs[1]))


def nameless(text: str) -> bool:
    """Only a kind of control and no name, like "button" or "the menu"."""
    return not split_kind(text)[0]


def has_kind(text: str) -> bool:
    return bool(split_kind(text)[1])
