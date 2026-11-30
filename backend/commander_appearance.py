"""Choose a male or female depiction for a fictional personnel portrait."""

from hashlib import sha256
import re
from unicodedata import combining, normalize


def canonical(value):
    normalized = normalize("NFKD", value.casefold())
    return "".join(character for character in normalized if not combining(character))


def names(values):
    return frozenset(canonical(values).split())


# Recognise familiar given-name cues conservatively. Unknown names and names
# with common usage for both depictions are left to the campaign's fallback.
MALE_NAMES = names("""
    abdelrahman abdullah abraham adam adrian alejandro aleksei alexander
    alfonso alistair andrei andres andrew anton antonio arjun arthur
    bartholomew benjamin bernard brian carlos charles christopher daniel
    darius david dmitri dominic eduardo edward elijah emilio ethan
    eugene ewan fabian felipe fernando francisco frederick gabriel george
    giacomo giorgio giovanni giuseppe gregory guillermo harold haruto
    hassan hector henry hiroshi ibrahim ibragim ignacio ilya isaac ivan jack
    jacob james javier joachim joao joel johann john jonathan jorge jose
    joseph joshua juan julio justin karl kazuo kenji kenzo klaus leon
    leonardo liam lorenzo louis lucas luis manuel marc marcelo mark martin
    mateo matthew matthias maximilian mehmet michael miguel mohamed
    mohammed muhammad nathan nicholas nikolai nils noah oliver omar oscar pablo
    patrick paul pedro peter philip quentin rafael rahul ramon richard
    robert roberto rodrigo russell sajid salman samuel santiago sebastian
    sergei sergio shigeru stefan stephen takeshi tariq thomas tobias
    tomas viktor vincent vladimir walter william xavier yusuf
    александр андрей антон владимир дмитрий иван николай сергей
    إبراهيم أحمد حسن خالد علي عمر محمد مصطفى يوسف
""")
FEMALE_NAMES = names("""
    abigail ada adriana aisha aiko akiko alexandra alice alicia amelia
    ana anastasia angela anita anna anne antonia anushka beatrice
    bianca carla carmen caroline catherine cecilia charlotte christina clara
    claudia constance cristina daniela diana dolores dorothy eleanor elena elise
    elizabeth emilia emily emma esmeralda esther eva evelyn fatima fernanda
    fiona francesca gabriela gloria grace hana hannah heidi
    helena himari honoka imogen ines irene isabel isabella jane janet jasmine
    jennifer jessica joanna josefina julia julieta justine karen katherine
    keiko kiera kristina laura leia liliana linda lucia luisa luna madeleine
    magdalena manuela margaret margarita maria mariana marie marisol
    martha mary matilda melissa miho monica naomi natalia natasha
    nicole nuria olivia paola patricia paula penelope priya rachel rebecca
    rosa rose roxana sabrina sakura salma sarah satomi selena sofia sophia
    stella sue sumaya susan svetlana tanya tatiana teresa valentina valeria vanessa
    veronica victoria violeta yasmin yelena yoko yukiho zainab zoe
    анастасия анна екатерина елена ирина мария наталья ольга татьяна
    أسماء آمنة زينب سارة سلمى عائشة فاطمة مريم ياسمين
""")

TITLES = frozenset("""
    adm admiral administrator cadet capt captain cdr cdre cddr chief cmdr
    col colonel commander commodore councillor dame director doctor dr ens
    ensign fleet flight general gen governor lieutenant lcl lcol lcdr lt
    lt-cmdr lieutenant-commander lieutenant-colonel major mgen minister mr
    mrs ms officer president professor radm rear scientist secretary senator
    sergeant sgt sir sub-lieutenant vice vadm
""".split())

NAME_WORD = re.compile(r"[^\W\d_]+(?:[-\N{HYPHEN}][^\W\d_]+)*")


def given_name(value):
    if not isinstance(value, str):
        return ""
    words = (part.group().replace("\N{HYPHEN}", "-") for part in NAME_WORD.finditer(canonical(value)))
    return next((word for word in words if word not in TITLES), "")


def appearance(name, scope):
    """Apply a given-name cue or a stable, evenly split choice by archive ID."""
    parts = given_name(name).split("-")
    if all(part in MALE_NAMES for part in parts):
        return {"presentation": "male", "basis": "name"}
    if all(part in FEMALE_NAMES for part in parts):
        return {"presentation": "female", "basis": "name"}
    game_id, race_id, commander_id = scope
    key = f"portrait:{game_id}:{race_id}:{commander_id}".encode("ascii")
    presentation = "female" if sha256(key).digest()[0] & 1 else "male"
    return {"presentation": presentation, "basis": "fallback"}
