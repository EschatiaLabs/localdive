"""Follow-ups to the last instant command: "a little more", "again", "one more".

The instant parser remembers the last run for a short window, so a follow-up repeats it through
the same instant path and the same safety gate as everything else. When the window expires or a
request is not a follow-up, the memory drops and normal handling resumes. Nothing new leaves the
machine: a follow-up only replays commands the person already asked for.
"""

import re
import time

from localdive.agent.commands import Command

WINDOW = 30.0
"""How long the last instant command stays available for a follow-up."""

_FOLLOWUP = re.compile(
    "|".join(
        [
            # English
            r"more",
            r"a(?:little| little)?(?:bit)?(?: bit)? more",
            r"some more",
            r"once more",
            r"one more",
            r"that again",
            r"(?:do|repeat) (?:it|that) again",
            r"again",
            r"repeat(?: that)?",
            # German
            r"mehr",
            r"etwas ?mehr",
            r"noch ?(?:mehr|einmal|mal|eine|eins|weiter|länger)",
            r"nocheinmal",
            r"weiter",
            r"wieder(?:hol(?:e|t|ung)?(?: ?(?:das|es))?)?",
            # French
            r"encore(?: ?un(?: ?peu| ?coup)?| ?un ?peu)?",
            r"un ?peu ?plus",
            r"recommence(?:z)?",
            # Spanish
            r"m[aá]s",
            r"un ?poco ?m[aá]s",
            r"una ?vez ?m[aá]s",
            r"(?:otra ?vez|de ?nuevo|rep[ií]t[eE])",
            # Italian
            r"ancora(?: ?un(?:a|po|')?( ?volta| ?p[oó]?)?)?",
            r"(?:di ?nuovo|ripeti|un(?:a|')? ?altra ?volta)",
            # Portuguese
            r"mais(?: ?um(?: ?pouco)?| ?pouco)?",
            r"(?:de ?novo|outra ?vez|repete|repita)",
            # Turkish
            r"daha(?: ?fazla| ?bir(?: ?kez)?| ?uzun)?",
            r"biraz ?daha",
            r"(?:bir ?daha|tekrar|yine)",
            # Japanese
            r"もっと(?:少し)?",
            r"もう一度",
            r"もう一回",
            r"繰り返(?:して|してください)",
            # Simplified Chinese
            r"再(?:来|做)?(?:一遍|一次|一点)",
            r"再多一点",
            r"更多",
            r"继续",
            r"重复(?:一遍|一次)?",
            # Arabic
            r"المزيد",
            r"أكثر(?: قليلا| قليلاً)?",
            r"مرة أخرى",
            r"كرر(?: ذلك)?",
            r"أعدها",
            # Hindi
            r"और",
            r"(?:थोड़ा|ज़रा|जरा)(?: सा)? और",
            r"एक बार और",
            r"एक और बार",
            r"(?:फिर से|दोबारा|दुबारा)(?: (?:करो|करें|कीजिए|कर दो))?",
            r"(?:(?:इसे|यह|वही) )?दोहरा(?:ओ|एँ|एं|इए|इये)",
            # Bengali
            r"আরও",
            r"আরো",
            r"আরেকটু",
            r"আর একটু",
            r"একটু(?: বেশি)?(?: আরও| আরো)?",
            r"আরেকবার",
            r"আর একবার",
            r"একবার (?:আরও|আরো)",
            r"(?:(?:এটা|এটি) )?(?:আবার|পুনরায়)(?: (?:করো|করুন|কর))?",
            r"(?:(?:এটা|এটি) )?পুনরাবৃত্তি (?:করো|করুন)",
            # Kiswahili
            r"zaidi",
            r"kidogo(?: tu)? zaidi",
            r"zaidi kidogo",
            r"tena",
            r"mara moja zaidi",
            r"mara nyingine(?: tena)?",
            r"rudia(?: (?:hiyo|tena|hilo))?",
            r"fanya(?: hivyo)? tena",
        ]
    ),
    re.IGNORECASE,
)

_last: list[Command] | None = None
_last_at = 0.0


def follow_up(request: str) -> list[Command] | None:
    """The remembered commands when the request is a follow-up, else None.

    Any request that is not a follow-up drops the memory, so a new command, a typed request or a
    model task always interrupts the follow-up window.
    """
    global _last, _last_at
    text = " ".join(request.split()).strip().strip(".!?。？！।").lower()
    if _last is not None and time.monotonic() - _last_at < WINDOW and _FOLLOWUP.fullmatch(text):
        return list(_last)
    _last = None
    return None


def remember(commands: list[Command]) -> None:
    """Keep a finished instant run available for follow-ups."""
    global _last, _last_at
    _last = list(commands)
    _last_at = time.monotonic()
