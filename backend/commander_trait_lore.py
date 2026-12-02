"""Compose small fictional observations from recorded commander traits."""

from hashlib import sha256


MOMENTS = {
    "vegetarian": (
        "{name} keeps a jar of smoked pepper paste for the days the canteen's vegetable stew tastes of nothing. "
        "People have learned to borrow a spoonful before sitting down.",
        "{name} knows which galley cooks can coax a decent supper out of shelf-stable greens. "
        "A handwritten list of their names goes wherever they do.",
        "{name} always volunteers to bring the meat-free dish to a shared meal. "
        "They keep adjusting the seasoning because someone invariably asks for the recipe.",
        "{name} brings a small bag of dried mushrooms on long trips. "
        "When the kitchen runs out of fresh supplies, their broth is the one people ask for.",
    ),
    "superstitious": (
        "{name} taps the edge of their desk twice before opening the first briefing of the day. "
        "They started calling it a sound check after someone noticed.",
        "{name} turns a worn coin over before signing anything that will be difficult to undo. "
        "Even colleagues who roll their eyes have learned to leave it on the desk.",
        "{name} keeps one particular pen for the first entry in a new log. "
        "When its ink dried up, they fixed the pen instead of replacing it.",
        "{name} waits until a cup of tea has stopped steaming before they read a difficult message. "
        "They insist the timing has served them well.",
    ),
    "delegates easily": (
        "{name} hands the draft over to the person who will actually have to carry it out. "
        "When that person rewrites half of it, they ask for an explanation and let the changes stand.",
        "{name} leaves an empty chair at planning meetings for someone doing the work on the ground. "
        "The person who takes it is often the one asked to lead the next meeting.",
        "{name} tells new team leads what must be done and exactly what they can decide for themselves. "
        "They keep the rest of their advice until someone asks.",
        "{name} asks a junior colleague to present the part of the plan they know best. "
        "If a question is directed back at them, they hand it to the colleague who did the work.",
    ),
    "diligent": (
        "{name} keeps a page at the back of each notebook for jobs small enough to fall out of the handover. "
        "It is usually the first page they read the next morning.",
        "{name} compares the final copy with the original notes before filing it. "
        "They use a different colour for corrections so the next reader can see exactly what changed.",
        "{name} checks that each loose end has an owner before closing a meeting. "
        "Their colleagues know a pencilled question mark means it will come up again.",
    ),
    "careful": (
        "{name} likes to test the smallest change that could answer the question. "
        "They keep a clear route back to the original plan.",
        "{name} asks what would make everyone stop and reconsider before they agree to begin. "
        "That answer goes on the same page as the plan.",
    ),
    "calm": (
        "{name} tends to lower their voice when a room gets loud. "
        "Once people lean in to listen, they can usually agree on the first thing to do.",
        "{name} brings water to long briefings and pours a glass for whoever has just received bad news. "
        "They give that person time to drink before asking for a decision.",
    ),
    "organized": (
        "{name} dates the top corner of every working note and empties the desk at the end of the day. "
        "There is one exception for anything the next shift needs to see first.",
        "{name} keeps spare labels clipped to the inside of their notebook. "
        "A misplaced folder rarely stays a mystery past the next coffee break.",
    ),
    "observant": (
        "{name} tends to notice the detail everyone else has learned to skip. "
        "They circle it quietly and wait to see if it happens twice.",
        "{name} watches how people work before asking questions about the procedure. "
        "Their notes often start with something as small as where someone put a form.",
    ),
    "analytical": (
        "{name} starts disagreements with two columns headed Observed and Assumed. "
        "They sometimes move their own explanation into the second column first.",
        "{name} reduces a crowded report to three numbers they can check against the record. "
        "The discarded figures stay in the margin for anyone who wants to argue.",
    ),
    "welcoming": (
        "{name} remembers who came in on the last intake and leaves a seat for them at break. "
        "They usually have a small story about their own first day ready to put people at ease.",
        "{name} learns which people never get asked for their opinion. "
        "At an awkward table, they will make sure one of them gets the first question.",
    ),
    "cheerful": (
        "{name} saves the best bad joke of the day for whoever takes the late shift. "
        "Most of the jokes are only funny because they insist on telling them with a straight face.",
        "{name} leaves small ridiculous drawings in the margins of their own notes. "
        "The people who borrow those notes have started checking the margins first.",
    ),
    "adaptable": (
        "{name} keeps the original plan visible while everyone tries the replacement. "
        "They like being able to point to the exact moment it stopped working.",
        "{name} brings one workable alternative to any meeting likely to run into trouble. "
        "They are just as happy to leave it folded if somebody else has a better idea.",
    ),
    "inventive": (
        "{name} has a habit of sketching an unfamiliar idea on whatever is nearest. "
        "Once, the back of a meal docket stayed pinned to the wall for a whole week.",
        "{name} keeps a box of cast-off parts and old diagrams for trying out ideas. "
        "They label the ones that failed so nobody wastes a good afternoon repeating them.",
    ),
    "direct": (
        "{name} writes difficult messages in the same voice they use across a table. "
        "They are willing to sit with someone afterwards and explain every word.",
        "{name} gives the bad news in the first sentence of a note. "
        "People have come to appreciate knowing which conversation they are about to have.",
    ),
    "modest": (
        "{name} uses a briefing to name the person who did the work first. "
        "They look uncomfortable whenever the thanks come back round to them.",
        "{name} keeps a copy of old team lists beside personal commendations. "
        "If asked about an award, they are more likely to start by talking about a colleague.",
    ),
    "driven": (
        "{name} likes an objective short enough to write on one line. "
        "Once they have it, they keep bringing the conversation back to the next unfinished step.",
        "{name} crosses tasks off with a thick pencil and leaves the page where everyone can see it. "
        "An unchecked box has been known to bring them back after supper.",
    ),
    "independent": (
        "{name} tests an objection privately before raising it in a crowded room. "
        "They try to bring an alternative with them, even when the answer is unpopular.",
        "{name} keeps a separate notebook for doubts about the accepted plan. "
        "If a doubt survives a second look, they will ask about it out loud.",
    ),
    "reserved": (
        "{name} takes breaks where conversation is easy to leave. "
        "A long acquaintance usually begins with a shared stretch of companionable silence.",
        "{name} prefers doing a favour quietly to being thanked in front of a room. "
        "Most people only work out who helped after they find the finished task.",
    ),
    "formal": (
        "{name} leaves the heading and order of a standard briefing exactly as they learned it. "
        "If someone finds a better way, they want it written down before the practice changes.",
        "{name} keeps an old copy of the regulations close to hand. "
        "It is full of slips of paper pointing to questions they have already had to settle.",
    ),
    "impatient": (
        "{name} starts tapping their pencil when a discussion comes back to the same point. "
        "They prefer a workable decision before the coffee goes cold.",
        "{name} reads the last page of a circular first to find out what it wants them to do. "
        "The people who send them long notes have learned to put the request at the top.",
    ),
    "skeptical": (
        "{name} keeps the receipts for a promise long after everyone else has filed the minutes. "
        "People who follow through tend to find them much easier to work with.",
        "{name} wants a second account before they pass on news heard in a corridor. "
        "Some colleagues find the questioning tiring until the original story turns out to be wrong.",
    ),
    "hesitant": (
        "{name} likes to sleep on decisions that will be hard to take back. "
        "A spare notebook at their bedside catches the questions that come up in the meantime.",
        "{name} drafts an answer before they send it and often keeps it in the outbox for another hour. "
        "Colleagues who need a quick decision have learned to ask face to face.",
    ),
    "vain": (
        "{name} checks their reflection in dark terminal glass before a public briefing. "
        "They spend almost as much time straightening the backdrop as they do rehearsing.",
        "{name} keeps a small polishing cloth folded inside their case. "
        "Friends have learned to schedule a photograph a few minutes later than they say.",
    ),
    "disordered": (
        "{name} keeps reminders on loose slips that migrate between pockets. "
        "They have a remarkable memory for the colour of the note they just lost.",
        "{name} can usually find a missing note in the stack under their mug. "
        "They insist the stack has an order, although the person covering their shift has yet to discover it.",
    ),
    "astronomy": (
        "{name} collects simple finder charts for skies they have known. "
        "They pass them to friends who ask where to look when the lights go down.",
        "{name} can lose an entire conversation to a clear view of the sky. "
        "They keep a record of the first object they pick out at a new posting.",
    ),
    "music": (
        "{name} taps out rhythms on the lid of their case when a conversation stalls. "
        "They only admit to practising when someone recognises the tune.",
        "{name} keeps a sketch of their latest arrangement folded inside a work notebook. "
        "The margins have more corrections than the briefing notes do.",
    ),
    "history": (
        "{name} reads old accounts of ordinary journeys and annotations to forgotten maps. "
        "A place feels easier to remember once they know what someone used to call it.",
        "{name} saves copies of disappearing local signs and departing ceremony programmes. "
        "They write the dates on the backs for whoever comes across them later.",
    ),
    "nature": (
        "{name} keeps a record of the smallest living thing they notice in a new place. "
        "Even a sprouting leaf in a window box earns a line.",
        "{name} takes the long route past any patch of green they can find. "
        "It is one of the few habits nobody can persuade them to schedule more efficiently.",
    ),
    "games": (
        "{name} carries a travel game with a few replacement pieces whittled from table scraps. "
        "They care much more about a good opponent than a complete set.",
        "{name} leaves half-played training games on their desk and comes back to them when a new move occurs. "
        "Visitors get asked what they would do before being told whose side they are on.",
    ),
    "scholarly": (
        "{name} borrows more reading than they can possibly finish and returns it with tidy slips marking the best pages. "
        "It is their preferred way of continuing a conversation.",
        "{name} follows intriguing claims back to the oldest source they can find. "
        "They often end up more interested in the margin notes than the original question.",
    ),
    "private": (
        "{name} decides for themselves when to speak about personal matters. "
        "Among closer friends, the surest way to earn their trust is to let them set the pace.",
        "{name} keeps personal correspondence in a different case from their work notes. "
        "People close to them know that helping with an ordinary errand is welcome.",
    ),
}

TRAIT_STYLES = {
    "careful": ("cautious", "methodical", "averse to risk", "deliberate", "detail-oriented", "conscientious"),
    "calm": ("calm", "patient", "composed", "even-tempered", "level-headed"),
    "organized": ("organised", "organized", "professional", "punctual", "disciplined", "reliable"),
    "observant": ("observant", "insightful", "perceptive", "good judge of character"),
    "analytical": ("analytical", "objective", "mathematician", "data-driven"),
    "welcoming": ("friendly", "warm", "agreeable", "courteous", "personable", "empathy", "empathetic",
                   "trusting", "faith in others", "good motivator", "many social interests"),
    "cheerful": ("cheerful", "optimistic", "enthusiastic", "prankster", "gregarious"),
    "adaptable": ("embraces change", "flexible and pragmatic", "resourceful", "collaborative"),
    "inventive": ("imaginative", "innovative", "problem-solver", "gifted", "tinkerer"),
    "direct": ("candid", "sincere", "honest", "blunt", "tactless"),
    "modest": ("modest", "humble", "self-aware"),
    "driven": ("ambitious", "enterprising", "results-oriented", "tenacious", "competitive", "born leader"),
    "independent": ("contrarian", "self-confident", "courageous", "independent", "insubordinate"),
    "reserved": ("distant", "gloomy", "dispassionate", "cold manner", "shy", "unapproachable"),
    "formal": ("stubborn", "authoritarian", "inflexible and dogmatic", "doesn't accept change easily",
               "follows orders without question", "will not delegate", "conservative", "traditionalist", "pedantic"),
    "impatient": ("aggressive", "combative", "impatient", "rude", "forceful"),
    "skeptical": ("suspicious", "no faith in others", "pessimistic", "resentful"),
    "hesitant": ("indecisive", "nervous", "yields to others", "hesitant"),
    "vain": ("vain", "arrogant", "narcissistic", "egomaniac", "debonaire"),
    "disordered": ("disorganised", "disorganized", "easily confused", "unkempt", "careless"),
    "astronomy": ("astronomy geek", "stargazer"),
    "music": ("talented musician", "musician"),
    "history": ("history buff", "historian"),
    "nature": ("nature buff", "gardener"),
    "games": ("war game enthusiast", "chess player", "gamer"),
    "scholarly": ("highly educated", "academic", "science fiction buff", "philosophy buff", "voracious reader"),
    "private": ("strange medical condition", "psychological problems", "substance abuse", "chronic pain"),
    "diligent": ("hardworking", "hard-working"),
}
STYLE_BY_TRAIT = {trait: style for style, traits in TRAIT_STYLES.items() for trait in traits}

FALLBACK = (
    "{name} keeps the note where a colleague first described them as “{trait}”. "
    "They have never decided whether they agree with it.",
    "{name} asked what had given them away the first time someone used “{trait}” to describe them. "
    "The answer became one of those stories the old hands enjoy retelling to newcomers.",
    "{name} once found “{trait}” written next to their name in the margin of a shared notebook. "
    "Their only response was to underline it and return the notebook to its usual shelf.",
    "{name} has heard the running joke about themselves and the word “{trait}” more times than they could count. "
    "They let people tell the story their own way, which is why no two versions are quite the same.",
)

BRANCH_PLACES = {
    "naval": ("Between watches", "While catching up with the watch team"),
    "ground": ("Between training periods", "Around the duty room"),
    "administrator": ("Between meetings", "Around the office"),
    "scientist": ("Between research sessions", "Around the workroom"),
}


def settings_for(person, links):
    settings = []
    if person.get("assigned") is True:
        for link in links:
            label = link.get("label")
            if not label:
                continue
            if link.get("kind") == "ship":
                settings.extend((f"Aboard {label}", f"Off duty aboard {label}"))
            elif link.get("kind") == "colony":
                colony = label.removeprefix("Sector headquarters: ")
                settings.extend((f"While posted at {colony}", f"Between duties at {colony}"))
            elif link.get("kind") == "naval-command":
                settings.extend((f"While serving with {label}", f"In stories told around {label}"))
    if school := person.get("education"):
        settings.append(f"In stories from their time at {school}")
    elif world := person.get("graduationWorld"):
        settings.append(f"In stories from their training on {world}")
    if world := (person.get("origin") or {}).get("world"):
        settings.append(f"In stories from {world}")
    if specialty := person.get("specialty"):
        settings.append(f"Around the {specialty.lower()} team")
    return settings or BRANCH_PLACES.get(person.get("branch"), ("Away from formal duties", "Around the workroom"))


def lore_entries(campaign, person, links):
    """Prepare vignettes on demand without editing the saved commander record."""
    traits = person.get("traits")
    if not isinstance(traits, list) or not traits:
        return []
    settings = settings_for(person, links)
    seed = (
        campaign.get("gameId"), (campaign.get("identity") or {}).get("raceId"), person["commanderId"],
    )
    entries = []
    for trait in traits:
        if not isinstance(trait, str) or not trait.strip():
            continue
        key = " ".join(trait.casefold().replace("’", "'").split())
        moments = MOMENTS.get(STYLE_BY_TRAIT.get(key, key), FALLBACK)
        draw = sha256(repr((*seed, key)).encode("utf-8")).digest()
        scene = settings[draw[1] % len(settings)]
        line = moments[draw[0] % len(moments)].format(name=person["name"], trait=trait)
        entries.append({"trait": trait, "narrative": f"{scene}, {line}"})
    return entries
