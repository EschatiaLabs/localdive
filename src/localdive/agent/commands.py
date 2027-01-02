"""Understand a simple request at once, without a model call.

"open Settings, then Appearance, and turn on dark mode" becomes three commands. A request that is
not completely clear gives None and a model decides, because a wrong command is worse than a slow
one. The words of each language are in phrases.py, the sentences in this file.
"""

import copy
import re
import sys
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass, replace
from functools import cache
from itertools import islice
from urllib.parse import quote_plus

from localdive.agent.phrases import (
    JAPANESE_TE,
    KEYS,
    LANGUAGES,
    LONG_KEYS,
    MODIFIERS,
    NUMBERS,
    SITES,
    TURKISH_STEMS,
    WEB_SEARCH,
)
from localdive.agent.targets import (
    KINDS,
    SAME,
    clean,
    fold,
    has_kind,
    nameless,
    normal,
    split_kind,
)

ACTIONS = (
    "open",
    "goto",
    "click",
    "double_click",
    "right_click",
    "toggle",
    "set",
    "type",
    "search",
    "press",
    "scroll",
    "drag",
    "switch",
    "close",
    "minimize",
    "wait",
    "point",
    "answer",
    "ask",
)


@dataclass(frozen=True)
class Command:
    """One step, the same for the instant parser, the decision model and the language model.

    click with on=True means "select": a control that is selected already stays as it is.
    set makes the value of a field, list or slider equal to text. press repeats amount times, and
    clicks a control named target instead when the window has one.
    """

    action: str
    target: str = ""
    text: str = ""
    keys: tuple[str, ...] = ()
    on: bool | None = None
    direction: str = ""
    amount: int = 0
    to: str = ""
    seconds: float = 0.0

    def __str__(self) -> str:
        """The command in plain words. Only text that gets typed stands in quotes."""
        name = self.target
        match self.action:
            case "goto":
                return f"go {name}" if name in ("back", "forward") else f"go to {name}"
            case "click" if self.on:
                return f"select {name}"
            case "toggle":
                verb = {True: "turn on", False: "turn off", None: "toggle"}[self.on]
                return f"{verb} {name}"
            case "set":
                return f'set {name} to "{self.text}"' if self.text else f"clear {name}"
            case "type":
                return f'type "{self.text}"' + (f" into {name}" if name else "")
            case "search":
                return f'search for "{self.text}"' + (f" in {name}" if name else "")
            case "press":
                keys = "+".join(self.keys)
                times = f" {self.amount} times" if self.amount > 1 else ""
                return f"press {name if name not in ('', keys) else keys}{times}" + (
                    f" or {keys}" if name not in ("", keys) else ""
                )
            case "scroll":
                if self.to:
                    end = self.to in ("top", "bottom")
                    return f"scroll to {'the ' if end else ''}{self.to}" + (
                        f" of {name}" if name else ""
                    )
                amount = f" {self.amount}" if self.amount else ""
                return f"scroll {self.direction}{amount}" + (f" in {name}" if name else "")
            case "drag":
                return f"drag {name} to {self.to}"
            case "switch":
                return f"switch to {name}"
            case "close" | "minimize":
                return f"{self.action} {name or 'the window'}"
            case "wait":
                return f"wait {self.seconds:g} seconds" if self.seconds else "wait"
            case "point":
                return f"point at {name}"
            case "answer" | "ask":
                return f'{self.action} "{self.text}"'
        return f"{self.action.replace('_', ' ')} {name}"


_HIDDEN = "[-]"
# The comma of "Cmd+," is a key and ends no clause, so parse() hides it like a quoted text.
_SIGN = "[\uf000-\uf0ff]"
_SHOW_SIGNS = {0xF000 + ord(sign): sign for sign in "+,.;!?"}
_SIGN_KEYS = {**_SHOW_SIGNS, 0xF000 + ord("+"): "plus", 0xF000 + ord(","): "comma"}
_LONG_KEYS = [(re.compile(rf"(?<!\w)(?:{long})(?!\w)"), key) for long, key in LONG_KEYS.items()]
# The long key names are plain words (a test checks it), so a text without any of their letters
# holds none of them. Most texts that keys() reads, such as long Chinese requests, hold none of
# these letters, so the ten substitutions are skipped.
_LONG_KEY_LETTERS = re.compile(
    f"[{re.escape(''.join(sorted(set(''.join(LONG_KEYS).replace('(?:', '')) - set('()|? '))))}]"
)
_ANY_SIGN = re.compile(_SIGN)
_KEY_WORDS = re.compile(r"[^\s+]+|\+(?=\s*$|\s*\+)")
_KEY_HYPHEN = re.compile(r"(?<=\w)-(?=\w)")
_KEY_SIGN = re.compile(
    rf"(?<!\w)(?:{'|'.join(word for word, key in KEYS.items() if key in MODIFIERS)})"
    r"(?:\+| \+ |-(?=[,.;]))([+,.;!?])",
    re.IGNORECASE,
)
_STRAIGHT = str.maketrans("“”„‟«»‘’‚‛", "\"\"\"\"\"\"''''")
_QUOTE = re.compile(r"\"([^\"]+)\"|(?<!\w)'(.+?)'(?!\w)|`([^`]+)`|「([^」]+)」|『([^』]+)』")
_END = r"(?P<end>[\s.!?…。？！।]*)"
_JA_SCRIPT = re.compile(r"[\u3040-\u30ff\u4e00-\u9fff]")
_JA_KANA = re.compile(r"[\u3040-\u30ff]")
_ZH_SCRIPT = re.compile(r"[\u4e00-\u9fff]")
_HI_SCRIPT = re.compile(r"[\u0900-\u097f]")
_BN_SCRIPT = re.compile(r"[\u0980-\u09ff]")
# Questions, conditions and choices go to the model, wherever they stand in the request.
_ZH_DOUBT = re.compile(r"[?？]|吗|呢|如果|要是|假如|除非|的话|万一|还是|或|要么|是否")
# Without spaces a name can swallow the next step: "打开记事本输入你好", "点击确定关闭窗口".
# A verb first or right before 按钮, 键, 框 or 栏 is part of the name: "退出登录", "保存按钮".
# A step joined by 然后 goes on, so no name holds such a word: "关闭电脑然后重启".
_ZH_BAD_NAME = (
    r"[，。！？；、]|(?:了|的|吗|呢|吧)$|^(?:某|一个|随便|任意)"
    r"|(?<=\S)(?:@click|@double|@right|@pick|按(?!钮)|敲|@type|@open|@goto|@switch|@close"
    r"|@turn_on|@turn_off|@copy|@paste|@cut|@save|@scroll|等待|稍等|然后|接着|之后|随后"
    r"|等(?=\d|[一二两三四五六七八九十]))(?!按钮|键|框|栏)"
)
# A clause holds at most this many connectors: one in "点击再来一局", a few in typed text such as
# "你好，世界". More go to the model, which keeps a long "输入a、b、c…" from taking k² steps.
_ZH_MOST = 8
# 打开 and 关闭 also mean "turn on" and "turn off": "关闭蓝牙" is no window to close, and
# "退出登录" and "退出全屏" are no windows either.
_ZH_SETTING = re.compile(r"蓝牙|通知|模式|wi-?fi|声音|开关|登录|全屏")
_JA_BAD_NAME = re.compile(
    r"[、。！？を]|(?:です|ます|した|ている|てる|ない|ません|ですか|ますか|の)$"
    r"|(?:入力|クリック|タップ|スクロール|検索|選択|コピー|ペースト|貼り付け)して"
    r"|(?:開い|開け|押し|打っ|書い|閉じ|戻っ|進ん|行っ|選ん|切り替え|待っ|探し)て"
)
_URL = re.compile(
    r"(?P<explicit>https?://\S+)|(?P<local>localhost|(?:\d{1,3}\.){3}\d{1,3})(?::\d+)?(?:/\S*)?"
    r"|(?:[\w-]+\.)+(?:com|org|net|edu|gov|io|dev|ai|co|me|info|tv|eu|uk|de|fr|es|it|pt|br|tr|nl"
    r"|ch|at|be|pl|se|no|dk|fi|ie|us|ca|au|nz|jp|kr|cn|in|ru|ua|gr|cz|ro|hu|mx|ar|cl|za|xyz"
    r"|online|site|shop|cloud|blog|news)(?::\d+)?(?:[/?#]\S*)?"
    r"|(?:[\w-]+\.){2,}app(?:[/?#]\S*)?",
    re.IGNORECASE,
)
_KIND_WORDS = re.compile("|".join(KINDS.values()))
# Turkish words that look like they end with a possessive ending.
_NO_ENDING = re.compile(r"(?:^| )(?:oyun|yayin|urun|gun|izin|sorun|butun|yakin|altin|bilin|kanun)$")
_NEW = re.compile(r"(?:an?|bir|eine?n?|une?|una|uma?|yeni) ")
_PERCENT = re.compile(
    r"(\d+(?:[.,]\d+)?) ?(?:%|percent|prozent|por ciento|pour cent"
    r"|प्रतिशत|परसेंट|শতাংশ|পার্সেন্ট|asilimia)"
)
_COMPUTER = re.compile(
    r"(?:computer|pc|laptop|mac|bilgisayar|rechner|ordenador|ordinateur|computador"
    r"|パソコン|コンピューター?|电脑|计算机|कंप्यूटर|कम्प्यूटर|लैपटॉप|पीसी|কম্পিউটার|ল্যাপটপ|পিসি|kompyuta)"
)
_CONTEXT_MENU = re.compile(r"(?:(?:context|right[- ]click|kontext) ?)?menu(?: context\w+)?")
# "7 artı 5 yap" is a calculation and no setting.
_SUM = re.compile(r"\d (?:arti|eksi|carpi|bolu)$")
_SINGLE_KEYS = ("enter", "esc", "tab", "space", "backspace", "page_up", "page_down")
_TEXT_STEPS = ("click", "double", "right", "press", "type")
_REDO = ("mod", "y") if sys.platform == "win32" else ("mod", "shift", "z")

Part = dict[str, str]
Made = Command | list[Command] | None


class _Language:
    """The sentences of one language, compiled once."""

    def __init__(self, code: str) -> None:
        self.code = code
        self.memo: dict[tuple[str, tuple[Command, bool] | None], tuple[Command, ...] | None] = {}
        self.folds: dict[str, str] = {}
        self.quotes: list[str] = []
        self.words = LANGUAGES[code]
        # For keys(), which reads many clauses of a long request.
        self.key_the = re.compile(rf"^(?:{self.words['the']})(?=\S\S)")
        self.key_word = re.compile(rf"^(?:{self.words['key']}) | (?:{self.words['key']})$")
        self.key_join = re.compile(f"{self.words['and']}|,|{self.words['then']}")
        rules = (
            _ARABIC
            if code == "ar"
            else _TURKISH
            if code == "tr"
            else _JAPANESE
            if code == "ja"
            else _CHINESE
            if code == "zh"
            else _HINDI
            if code == "hi"
            else _BENGALI
            if code == "bn"
            else (
                *(_GERMAN if code == "de" else _SWAHILI if code == "sw" else ()),
                *_RULES,
            )
        )
        self.rules = [
            (re.compile(pattern + _END), make)
            for rule, make in rules
            if (pattern := self.expand(rule)) is not None
        ]
        if code == "ja":
            self.start = self.compile(r"(?:[\s、,]*@please[\s、,]*)*[\s、,]*")
            self.thanks = self.compile(r"(?:[\s、,]*@thanks)+(?=[\s.!?…。？！]*$)")
        elif code == "zh":
            self.start = self.compile(r"(?:[\s、，,]*@please[\s、，,]*)*[\s、，,]*")
            self.thanks = self.compile(r"(?:[\s、，,]*@thanks)+(?=[\s.!?…。？！]*$)")
        else:
            self.start = self.compile(r"(?:[¿¡\s]*@please(?=[\s,:])[\s,:]*)*[¿¡\s]*")
            self.thanks = self.compile(r"(?:[\s,]+@thanks)+(?=[\s.!?…।]*$)")
        self.lead = self.compile("@lead")
        self.articles = self.compile(r"@the+(?=\S)")
        # "Minimize" is also Portuguese, so the English words count everywhere.
        self.pronoun = self.compile(f"@pronoun|{LANGUAGES['en']['pronoun']}")
        self.vague = self.compile("@vague")
        self.unsure = self.compile(
            "@unsure"
            if code in ("ja", "zh")
            else r"(?:(?<=^)|(?<=[\s,.;:!?।]))(?:@unsure|@not)(?=$|[\s,.;:!?।])"
            if code in ("hi", "bn")
            else r"(?<!\w)@unsure(?!\w)|(?<=[\w,] )(?<!do )@not(?!\w)"
        )
        self.no_name = self.compile(r"@no_name|@no_name\s.*|@and(?:\s.*)?")
        self.no_text = self.compile("@no_text")
        self.no_note = self.compile("@no_note")
        self.bad_name = self.compile(_ZH_BAD_NAME if code == "zh" else "(?!)")
        self.field = self.compile(r"(?:^|.*[\s-])@field(?!\w).*")
        # Turkish, Japanese, Chinese, Hindi and Bengali say these words first, others last.
        sov = code in ("tr", "ja", "zh", "hi", "bn")
        self.in_it = self.compile(
            r"@in_it[\s、,]*"
            if code == "ja"
            else r"@in_it[\s、，,]*"
            if code == "zh"
            else r"@in_it\s+"
            if code in ("tr", "hi", "bn")
            else r"[\s,]+@in_it(?=[\s.!?…]*$)"
        )
        self.by_it = self.compile(
            r"^(?:@by_it|@over_there)"
            if code in ("ja", "zh")
            else r"^(?:@by_it|@over_there)\s"
            if sov
            else r"(?:^|[\s'])(?:@by_it|@over_there)$"
        )
        self.over_there = self.compile(r"\s@over_there$")
        self.at = self.compile("@at (?=.)")
        self.and_ = self.compile(r"\s@and\s")
        self.filler = self.compile(r"(?<=\w)(?: @filler)+(?= )")
        steps = "|".join(f"@{name}" for name in _TEXT_STEPS)
        self.text_step = self.compile(
            rf".+(?:を|と)(?:{steps})"
            if code == "ja"
            else rf"(?:{steps}) ?.+"
            if code == "zh"
            else rf".+ (?:{steps})"
            if code in ("tr", "hi", "bn")
            else rf"(?:@please )*(?:{steps})[ :].+"
        )
        if code == "ja":
            te = "|".join(rf"(?<={ending})" for ending in JAPANESE_TE.split("|"))
            not_suffix = r"(?!ください|下さい|くれ|もらえ|ほしい|ね|い|あ|お|み|しま|は|も)"
            self.connector = self.compile(
                rf"(?P<strong>[\s、,]*(?:;|[-=]*>|→|(?<!\s)[.!?]+(?=\s)|[。！？]+[\s]*"
                rf"|(?:{te})から[\s、,]*(?:@then[\s、,]*)?"
                rf"|(?:[\s、,]+|(?:{te}))@then[\s、,]*)[\s、,]*)"
                rf"|[\s]*[、,][\s]*(?:@then[\s、,]*)?"
                rf"|(?:{te}){not_suffix}[\s]*"
            )
        elif code == "zh":
            self.connector = self.compile(
                r"(?P<strong>\s*(?:[;；。！]|[-=]*>|→|(?<!\s)[.!](?=\s)|[，,、]?\s*@then)[\s，,]*)"
                r"|\s*[，,、]\s*"
            )
        else:
            stems = TURKISH_STEMS.split("|") if code == "tr" else []
            converb = "|".join(rf"(?<=\b{stem})" for stem in stems) or "(?!)"
            # "Firefox'u aç example.com'a git": the verb ends a step, with or without a comma.
            verbs = ("ac", "kapat", "tikla", "bas", "sec", "git", "gir", "gec") if stems else ()
            ended = "|".join(rf"(?<=[iuae] {verb})" for verb in verbs) or "(?!)"
            self.connector = self.compile(
                rf"(?P<strong>[\s,]*(?:;|[-=]*>|→|(?<!\s)[.!?।]+(?=\s)|(?<=[\s,])@then(?=[\s,])"
                rf"|(?:{converb})y?[iu]p(?=\s)(?:\s+@then)?)[\s,]*)"
                rf"|\s*,\s*(?:@and\s+)?|\s+@and\s+|(?:{ended})\s+"
            )

    def expand(self, pattern: str) -> str | None:
        """Put the words of this language into a pattern. None when it has no such words."""
        pattern = re.sub(r"@([A-Z])", lambda group: _GROUPS[group[1]], pattern)
        while names := re.findall(r"@([a-z_]+)", pattern):
            if any(name not in self.words for name in names):
                return None
            pattern = re.sub(r"@([a-z_]+)", lambda name: f"(?:{self.words[name[1]]})", pattern)
        return pattern

    def compile(self, pattern: str) -> re.Pattern[str]:
        return re.compile(self.expand(pattern) or "(?!)")

    def steps(self, text: str, before: tuple[Command, bool] | None = None) -> list[Command] | None:
        """Every command of a sentence, split where both sides are commands."""
        if self.code == "ar" and not re.search(r"[\u0600-\u06ff]", text):
            return None
        if self.code == "hi" and not _HI_SCRIPT.search(text):
            return None
        if self.code == "bn" and not _BN_SCRIPT.search(text):
            return None
        plain = self.folded(text)
        if self.code == "ar":
            # Match Arabic commas at their original offsets, outside protected quotes.
            plain = plain.replace("،", ",")
        if self.code == "ja" and not _JA_SCRIPT.search(plain):
            return None
        if self.code == "zh" and (
            not _ZH_SCRIPT.search(plain) or _JA_KANA.search(plain) or _ZH_DOUBT.search(plain)
        ):
            return None
        for count, split in enumerate(self.connector.finditer(plain)):
            left, right = text[: split.start()], text[split.end() :]
            if self.code == "zh" and count > _ZH_MOST:
                break  # every later left side is crowded too, see read_clause
            if self.code == "zh" and self.split_up(plain[: split.start()]):
                break  # every later left side holds the same marks
            if self.thanks.match(plain, split.start()) or left.count("(") > left.count(")"):
                continue
            first = self.clause(left, before)
            if not first or not right:
                continue
            strong = split["strong"] is not None
            comma = "," in split[0] or "、" in split[0]
            rest = self.steps(right, (first[-1], strong or comma))
            if not rest:
                continue
            if self.code == "tr" and not strong and " " not in left.strip() and self.clause(text):
                # "Kaydet ve kapat düğmesine tıkla": one button or two steps.
                return None
            if self.code == "ja" and not strong and not comma and self.clause(text):
                # "保存して閉じるボタンをクリック": one button or two steps without quotes/comma.
                return None
            last = first[-1]
            free_text = last.action == "type" and not last.target and last.text[0] < "\ue000"
            if free_text and not strong and not self.text_step.fullmatch(self.folded(right)):
                # "type salt and press enter" is two steps, "type stop and go back" may be text.
                return None
            return first + rest
        if self.code == "zh" and self.split_up(plain, whole=True):
            # Not one clause either. Reading it as one at every depth made long requests slow.
            return None
        return self.clause(text, before)

    def split_up(self, plain: str, whole: bool = False) -> bool:
        """Whether folded Chinese holds a ，, ； or 。 that no single clause can hold.

        The marks count after "首先，" and before a final 。. Names and unquoted text refuse
        them, only the whole of "在搜索框中输入你好，世界" types them. A second step with 在
        after the mark, as in "在搜索框中输入你好，在消息框中输入世界", is left to the model.
        """
        begin = self.start.match(plain).end()  # type: ignore[union-attr]
        polite = self.thanks.search(plain, begin)
        body = plain[begin : polite.start() if polite else len(plain)].rstrip(" .!?…。？！")
        mark = re.search("[，；。]", body)
        if not mark:
            return False
        then = self.words["then"]
        again = re.search(rf"(?:[，；。、,]|{then})\s*(?:(?:{then})\s*)?在", body[mark.start() :])
        return not (whole and body.startswith("在") and not again)

    def fresh(
        self, folds: dict[str, str] | None = None, quotes: list[str] | None = None
    ) -> "_Language":
        """This language with an empty memo, for one parse() call and one thread only.

        folds is shared by the languages of that call: folding does not depend on the language.
        quotes holds the hidden quoted texts of that call, for the checks that must read them.
        """
        lang = copy.copy(self)
        lang.memo = {}
        lang.folds = {} if folds is None else folds
        lang.quotes = [] if quotes is None else quotes
        return lang

    def folded(self, text: str) -> str:
        """fold(text), once per parse() call: every language reads the same parts many times."""
        plain = self.folds.get(text)
        if plain is None:
            plain = self.folds[text] = fold(text)
        return plain

    def clause(
        self, text: str, before: tuple[Command, bool] | None = None
    ) -> list[Command] | None:
        """The command of one clause. before is the command in front of it, for "then X"."""
        # steps() and typed() read the same clause again for every split around it, 2^k times
        # in "在搜索框中输入a、b、c…". The result depends only on text and before (commands are
        # frozen), so each is read once, in a memo that lives as long as one parse() call.
        key = (text, before)
        if key not in self.memo:
            found = self.read_clause(text, before)
            self.memo[key] = None if found is None else tuple(found)
        kept = self.memo[key]
        return None if kept is None else list(kept)

    def read_clause(
        self, text: str, before: tuple[Command, bool] | None = None
    ) -> list[Command] | None:
        plain = self.folded(text)
        if self.code == "zh":
            crowded = islice(self.connector.finditer(plain), _ZH_MOST, None)
            if next(crowded, None):
                return None  # more than _ZH_MOST connectors
        verb = re.match(r"\s*\S+(?: sie)?", plain)
        if verb and (filler := self.filler.match(plain, verb.end())):
            text = text[: filler.start()] + text[filler.end() :]
            plain = self.folded(text)
        never = self.words.get("never")
        if never and re.search(never, text.lower()):
            return None
        begin = self.start.match(plain).end()  # type: ignore[union-attr]
        if lead := self.lead.match(plain, begin):
            # "それからOKをクリック" goes on from an earlier request. In "そして父になるを検索" the
            # same word may belong to the text, so a model reads that.
            steps = self.clause(text[lead.end() :], before)
            own_text = steps and steps[0].text and not steps[0].target
            return None if own_text and steps[0].text[0] < "\ue000" else steps
        polite = self.thanks.search(plain, begin)
        end = polite.start() if polite else len(plain)
        find = (
            self.in_it.match
            if self.code in ("tr", "ja", "zh", "hi", "bn")
            else self.in_it.search
        )
        if found := find(plain, begin, end):
            # "click the Name field and type Ada into it": the caret is there after the first step.
            without = text[: found.start()] + text[found.end() :]
            return self.clause(without, before) if before else None
        for pattern, make in self.rules:
            if not (found := pattern.fullmatch(plain, begin, end)):
                continue
            if isinstance(make, Command):
                return [self.labelled(make, text[begin:end], before)]
            part = {
                name: text[slice(*found.span(name))]
                for name, value in found.groupdict().items()
                if value is not None
            }
            at_end = "text" in part and found.end("text") == found.start("end")
            part["last"] = "yes" if at_end else ""
            part["polite"] = "yes" if polite else ""
            if made := make(self, part):
                return made if isinstance(made, list) else [made]
        if self.code == "ar":
            # Require an explicit verb after ثم, never infer a click from a fragment.
            return None
        return self.inherit(text[begin:end].rstrip(" .!?…。？！।"), before) if before else None

    @staticmethod
    def labelled(make: Command, text: str, before: tuple[Command, bool] | None) -> Command:
        """After "click Edit" a Copy that the window shows is meant, otherwise the shortcut."""
        words = text.strip(" .!?…。？！।")
        if make.action != "press" or not before or before[0].action != "click" or " " in words:
            return make
        return replace(make, target=words)

    def inherit(self, text: str, before: tuple[Command, bool]) -> list[Command] | None:
        """ "open Settings, then Appearance": the name alone means the same kind of step."""
        last, strong = before
        at = self.at.match(self.folded(text))
        if last.action == "press" and strong and (keys := self.keys(text)):
            return keys
        if self.code == "zh":
            # Without spaces "打开Spotify，播放音乐" would click 播放音乐.
            return None
        if last.action not in ("click", "open") or not (strong or at):
            return None
        name = self.name(text[at.end() :] if at else text, "dative")
        if not name or len(name.split()) > 4:
            return None
        # "open Spotify, play some music" goes on with a verb that is not known here.
        known = name[0].isupper() or " " not in name or normal(name) in SAME
        return [Command("click", name)] if known else None

    def name(self, raw: str, case: str = "", field: bool = False) -> str | None:
        """The name of one control, or None when the words may mean something else."""
        text = clean(raw).strip(" ,:;.、。")
        article = self.articles.match(self.folded(text))
        if article:
            text = text[article.end() :]
        if self.pronoun.fullmatch(self.folded(text)) or self.vague.match(text):
            return None
        if case and self.code == "tr":
            text = _without_case(text, case)
        plain = self.folded(text)
        if (
            not text
            or f"{plain} " in self.words["the"].split("|")
            or (self.no_name.fullmatch(plain) and not text[0].isupper())
            # "Drücke nicht Enter" asks not to press it. "Nicht speichern" is the name of a button.
            or (self.code == "de" and re.match(r"(?:nicht|nie|niemals|keine?[nrs]?)\b", text))
            or self.unsure.search(plain)
            or self.by_it.search(plain)
            or re.search("[,;]", plain)
            or (self.code == "ja" and _JA_BAD_NAME.search(plain))
            # "Chrome'da Ayarlar" is Ayarlar in Chrome, not a control with that whole name.
            or (self.code == "tr" and re.search(r"\w'[dt][ae](?:ki)? ", plain))
            or (self.code == "zh" and self.bad_name.search(plain))
        ):
            return None
        if split := self.and_.search(plain):
            # "Terms and Conditions" is a name, "Save and go to the next page" is none.
            right = text[split.end() :]
            if (
                self.articles.search(self.folded(right))
                or len(right.split()) > 3
                or self.clause(right)
            ):
                return None
        if field or plain in ("menu", "editor") or not nameless(text):
            return text
        # "the file" has no name, but File without an article is the name of a menu.
        return None if article or text.islower() else text

    def typed(self, part: Part) -> str | None:
        """The text to type exactly as written, or None when it may describe the text."""
        if "quoted" in part:
            return part["quoted"]
        text = part["text"].strip()
        if part["last"]:
            if part["polite"]:
                return None
            text += part["end"].strip() if part["end"].strip() != "." else ""
        plain = self.folded(text)
        key = KEYS.get(plain) in ("enter", "esc", "tab", "backspace")
        if self.no_text.fullmatch(plain) or (key and "word" not in part):
            return None
        if self.over_there.search(plain):
            return None
        for split in self.connector.finditer(plain):
            if self.clause(text[split.end() :]):
                return None
        return text

    def keys(self, raw: str) -> list[Command] | None:
        """ "ctrl and c" is one chord, "tab and enter" are two keys, anything else is None."""
        plain = self.folded(raw.strip(" .,。、।"))
        if _ANY_SIGN.search(plain):
            plain = re.sub(f"-(?={_SIGN})", "+", plain).translate(_SIGN_KEYS)
        if self.code == "ja":
            plain = unicodedata.normalize("NFKC", plain)
            plain = re.sub(r" ?キー$", "", plain)
            plain = plain.replace("と", " ")
        elif self.code == "zh":
            plain = unicodedata.normalize("NFKC", plain)
            plain = re.sub(r" ?键$", "", plain)
            plain = re.sub(r"(?<=\S)(?:和|加|跟)(?=\S)", " ", plain)
        plain = self.key_the.sub("", plain)
        plain = self.key_word.sub("", plain)
        if _LONG_KEY_LETTERS.search(plain):
            for pattern, key in _LONG_KEYS:
                plain = pattern.sub(key, plain)
        chords: list[tuple[str, ...]] = []
        chord: list[str] = []
        words = _KEY_WORDS.findall(_KEY_HYPHEN.sub("+", plain))
        for word in words:
            if self.key_join.fullmatch(word):
                continue
            key = KEYS.get(word, "")
            if (
                not key
                and re.fullmatch(r".|f\d\d?", word)
                and (self.code not in ("ja", "zh", "hi", "bn") or word.isascii())
            ):
                key = word
            elif not key and word in NUMBERS:
                key = str(NUMBERS[word])
            if not key or re.fullmatch(_HIDDEN, key):
                return None
            chord.append(key)
            if key not in MODIFIERS:
                chords.append(tuple(chord))
                chord = []
        if chord and (chords or len(chord) > 1):
            return None
        chords += [tuple(chord)] if chord else []
        if len(chords) > 1 and any(len(keys[-1]) == 1 and len(keys) == 1 for keys in chords):
            return None
        # A window can have a button with the name of the key, like the 7 of a calculator.
        return [
            Command("press", keys[0] if len(keys) == 1 and len(keys[0]) == 1 else "", keys=keys)
            for keys in chords
        ]


def _number(text: str) -> float:
    plain = unicodedata.normalize("NFKC", fold(text)).replace(",", ".")
    return float(NUMBERS.get(plain) or plain)


def _without_case(text: str, case: str) -> str:
    """Take the Turkish case ending off: "Ayarlar'a" is Ayarlar, "düğmesine" is düğmesi."""
    plain = fold(text)
    if found := re.search(rf"(?:(?<=[\w)%])'|(?<={_SIGN})'|(?<={_HIDDEN})'?)\w{{1,5}}$", plain):
        return text[: found.start()]
    if _KIND_WORDS.fullmatch(plain.rpartition(" ")[2]):
        return text
    endings = {
        "dative": (r"(?<=[iu])n[ae]$", r"(?<=[aeiou])y[ae]$", r"(?<=[^aeiou\s])[ae]$"),
        "accusative": (r"(?<=[iu])n[iu]$", r"(?<=[aeiou])y[iu]$", r"(?<=[^aeiou\s])[iu]$"),
        "genitive": (r"(?<=[iu])n[iu]n$", r"(?<=[aeiou])n[iu]n$", r"(?<=[^aeiou\s])[iu]n$"),
        "ablative": (r"(?<=[iu])nd[ae]n$", r"[dt][ae]n$"),
        "locative": (r"(?<=[iu])nd[ae]$", r"[dt][ae]$"),
    }[case]
    for index, ending in enumerate(endings):
        if not (found := re.search(ending, plain)):
            continue
        if index == 0 and _NO_ENDING.search(plain[: found.start() + 1]):
            continue
        stem = text[: found.start()]
        return stem[:-1] + "k" if stem[-1:] == "ğ" else stem
    return text


def _on(action: str, case: str = "", **fields: object) -> Callable[[_Language, Part], Made]:
    """A command for the control, window or app that the sentence names."""

    def make(lang: _Language, part: Part) -> Made:
        name = lang.name(part["target"], case)
        return Command(action, name, **fields) if name else None  # type: ignore[arg-type]

    return make


def _toggle(on: bool | None = None, case: str = "") -> Callable[[_Language, Part], Made]:
    """ "turn off Wi-Fi and Bluetooth" are two controls. Only the last one has a case ending."""

    def make(lang: _Language, part: Part) -> Made:
        raw, pieces, start = part["target"], [], 0
        # Arabic writes its "and" in front of the next word: "البلوتوث والواي فاي".
        joined = (
            rf"\s{lang.words['and']}\s?"
            if lang.code == "ar"
            else rf"\s(?:{lang.words['and']})\s"
        )
        for split in re.finditer(rf"\s*,\s*|{joined}", fold(raw)):
            pieces.append(raw[start : split.start()])
            start = split.end()
        names = [*(lang.name(piece) for piece in pieces), lang.name(raw[start:], case)]
        if not all(names) or (on is False and _COMPUTER.fullmatch(fold(str(names[-1])))):
            return None
        return [Command("toggle", str(name), on=on) for name in names]

    return make


def _clicks(lang: _Language, part: Part) -> Made:
    name = lang.name(part["target"], "dative")
    times = int(_number(part["number"]))
    return [Command("click", name)] * times if name and times <= 20 else None


def _clicks_more(lang: _Language, part: Part) -> Made:
    """ "点击允许一次" clicks Allow once: without spaces 一次 belongs to the name."""
    return _clicks(lang, part) if _number(part["number"]) >= 2 else None


def _press(lang: _Language, part: Part) -> Made:
    """Keys of the keyboard, otherwise a button on the screen."""
    raw = part["target"]
    times = 2 if "twice" in part else int(_number(part.get("number", "1")))
    bare = _without_case(raw, "dative") if lang.code == "tr" else raw
    if keys := lang.keys(bare):
        return [replace(step, amount=times if times > 1 else 0) for step in keys]
    name = lang.name(raw, "dative")
    if not name or "key" in part:
        return None
    return Command("double_click", name) if "twice" in part else [Command("click", name)] * times


def _key_alone(lang: _Language, part: Part) -> Made:
    """ "Ctrl+C" or "Enter" as the whole request."""
    keys = lang.keys(part["target"])
    if keys and len(keys) == 1:
        chord = keys[0].keys
        if len(chord) > 1 or chord[0] in _SINGLE_KEYS:
            return keys
    return None


def _from_menu(lang: _Language, part: Part) -> Made:
    """ "click New note in the File menu": open the menu first, unless it has no name."""
    name, menu = lang.name(part["target"]), lang.name(part["place"])
    if not name or not menu:
        return None
    opened = _CONTEXT_MENU.fullmatch(fold(menu))
    return Command("click", name) if opened else [Command("click", menu), Command("click", name)]


def _pick_from(lang: _Language, part: Part) -> Made:
    """ "choose Large in the text size list" sets the list, "select a.txt in the list" selects."""
    name = lang.name(part["target"], "accusative")
    place = lang.name(part["place"], "ablative", field=True)
    if not name or not place or not has_kind(place):
        return None
    if split_kind(place)[1] == "menuitem":
        return [Command("click", place), Command("click", name)]
    return Command("click", name, on=True) if nameless(place) else Command("set", place, text=name)


def _set(lang: _Language, part: Part) -> Made:
    name = lang.name(part["target"], "accusative", field=True)
    text = part.get("quoted") or part["text"].strip()
    plain = fold(text)
    # "set a reminder to buy milk" makes something new, it is no value of a control.
    if not name or _NEW.match(fold(part["target"])) or lang.and_.search(plain):
        return None
    if re.fullmatch(lang.words.get("pronoun", ""), plain):
        return None
    if lang.code == "tr" and not re.search(rf"(?:[iu]|{_HIDDEN})$", fold(part["target"])):
        return None
    if _SUM.search(fold(part["target"])):
        return None
    for key, on in (("on", True), ("off", False)):
        if key in lang.words and re.fullmatch(lang.words[key], plain):
            return Command("toggle", name, on=on)
    if amount := _PERCENT.fullmatch(plain):
        text = amount[1]
    return Command("set", name, text=text)


def _set_number(lang: _Language, part: Part) -> Made:
    name = lang.name(part["target"], "accusative", field=True)
    if not name or _SUM.search(fold(part["target"])):
        return None
    return Command("set", name, text=f"{_number(part['number']):g}")


def _clear(lang: _Language, part: Part) -> Made:
    name = lang.name(part["target"], "accusative", field=True)
    if not name or not (lang.field.fullmatch(fold(part["target"])) or has_kind(name)):
        return None
    return Command("set", name)


def _type(lang: _Language, part: Part) -> Made:
    text = lang.typed(part)
    if text and "target" in part:
        name = lang.name(part["target"], "dative", field=True)
        return Command("type", name, text=text) if name else None
    return Command("type", text=text) if text else None


def _type_field(lang: _Language, part: Part) -> Made:
    """ "put milk in the New todo field": only a field makes these words an input."""
    return _type(lang, part) if lang.field.fullmatch(fold(part["target"])) else None


def _type_free(lang: _Language, part: Part) -> Made:
    """Text without quotes and without a field. "hello in Word" could be text and place."""
    text = part["text"]
    if lang.code == "tr":
        place = re.match(r"\S+'(?:[dt][ae]n?|y?[ae]) ", fold(text))
    elif lang.code == "ja":
        ja_place = re.match(r"[A-Za-z0-9\u30a0-\u30ff\u4e00-\u9fff]+に\S", text)
        place = ja_place or _JA_BAD_NAME.search(text)
    elif lang.code == "zh":
        # "输入你好按回车" may be one text or two steps, and "在Word里" is a place.
        place = re.search(
            r"[，。；]|按|点击|单击|双击|右键|打开|关闭|切换|滚动|(?:到|进|在).{1,12}(?:里|中|内)$",
            text,
        )
    elif lang.code == "ar":
        # "اكتب مرحبا في مربع البحث" names a place the rules do not read.
        place = re.search(r" (?:في|داخل|على|إلى|الى|مع) \S+(?: \S+){0,2}$", text)
    elif lang.code == "hi":
        place = re.search(r" (?:में|पर|को|के अंदर) ", text)
    elif lang.code == "bn":
        place = re.search(r"(?:-এ|-তে| এ| তে| মধ্যে) ", text)
    else:
        place = re.search(
            rf" (?:{lang.words['in']}|{lang.words['into']}) ((?:{lang.words['the']})?)"
            r"(\S+(?: \S+){0,2})$",
            fold(text),
        )
        place = place if place and (place[1] or text[place.start(2)].isupper()) else None
    return None if place else _type(lang, part)


def _write(lang: _Language, part: Part) -> Made:
    """ "write a poem" asks for a text, "write hello" is the text."""
    return None if lang.no_note.fullmatch(fold(part["text"])) else _type_free(lang, part)


def _search(site: str = "", here: bool = False) -> Callable[[_Language, Part], Made]:
    def make(lang: _Language, part: Part) -> Made:
        text = lang.typed({**part, "polite": ""})
        if not text:
            return None
        if found := lang.articles.match(fold(text)):
            text = text[found.end() :]
        address = SITES.get(fold(part.get("site", "")), site)
        if address:
            return Command("goto", address, text=text)
        return Command("search", "page" if here else "", text=text) if text else None

    return make


def _scroll(direction: str) -> Callable[[_Language, Part], Made]:
    def make(lang: _Language, part: Part) -> Made:
        amount = 3 if "some" in part else 15 if "many" in part else 5
        if "number" in part:
            amount = int(_number(part["number"])) * (
                10 if "pages" in part else 5 if "times" in part else 1
            )
        name = ""
        if "target" in part:
            found = lang.name(part["target"], "locative", field=True)
            found = found and _without_case(found, "accusative") if lang.code == "tr" else found
            if not found:
                return None
            name = "" if nameless(found) else found
        return Command("scroll", name, direction=direction, amount=amount)

    return make


def _scroll_end(direction: str, end: str) -> Callable[[_Language, Part], Made]:
    def make(lang: _Language, part: Part) -> Made:
        name = lang.name(part["target"], "genitive", field=True) if "target" in part else ""
        if name is None:
            return None
        return Command("scroll", "" if nameless(name) else name, direction=direction, to=end)

    return make


def _scroll_to(lang: _Language, part: Part) -> Made:
    name = lang.name(part["target"], "dative")
    return Command("scroll", to=name) if name else None


def _wait(factor: int) -> Callable[[_Language, Part], Made]:
    return lambda lang, part: Command("wait", seconds=_number(part["number"]) * factor)


def _drag(lang: _Language, part: Part) -> Made:
    name, to = lang.name(part["target"], "accusative"), lang.name(part["place"], "dative", True)
    return Command("drag", name, to=to) if name and to else None


def _open(lang: _Language, part: Part) -> Made:
    raw = part["target"].strip() + part["end"].strip(" .!…।")
    if lang.quotes:
        # Quoted text stands as one hidden character until parse() shows it again, so
        # open "example.com" would look for an app unless the address check reads it here.
        raw = re.sub(_HIDDEN, lambda char: lang.quotes[ord(char[0]) - 0xE000], raw)
    candidate = _without_case(raw, "dative") if lang.code == "tr" else raw
    candidate = candidate.rstrip(" .!…。？！")
    address = (
        None
        if (lang.code in ("ja", "zh") and _JA_SCRIPT.search(candidate))
        else _URL.fullmatch(candidate)
    )
    if address:
        if address["explicit"]:
            return Command("goto", address[0])
        scheme = "http" if address["local"] else "https"
        return Command("goto", f"{scheme}://{address[0]}")
    name = lang.name(part["target"], part.get("case", "accusative"))
    if not name or (len(name.split()) > 5 and not has_kind(name)):
        return None
    # "Privacy and security" is one page, "spotify and play some music" are two wishes.
    if re.search(rf" (?:{lang.words['and']}) \S+ [a-z]", name):
        return None
    if lang.code == "zh" and _ZH_SETTING.search(fold(name)):
        return None
    return Command("open", name)


def _go(lang: _Language, part: Part) -> Made:
    return _open(lang, {**part, "case": "dative"})


def _switch(lang: _Language, part: Part) -> Made:
    name = lang.name(part["target"], "dative")
    if not name:
        return None
    if split_kind(name)[1] in ("", "app", "window"):
        return Command("switch", name)
    return Command("click", name)


def _close(lang: _Language, part: Part) -> Made:
    name = lang.name(part["target"], part.get("case", "accusative"))
    if not name or re.search(
        r"(?<!\w)(?:tab|sekme\w*|pestana|onglet|scheda|aba|kichupo)$"
        r"|(?:^|\s)(?:टैब|ট্যাব(?:ে|টি|টা)?)$|タブ$|标签页?$",
        fold(name),
    ):
        return None
    if _COMPUTER.fullmatch(fold(name)):
        return None
    if lang.code == "zh" and _ZH_SETTING.search(fold(name)):
        return None
    return Command("close", name) if len(name.split()) <= 5 else None


def _point(lang: _Language, part: Part) -> Made:
    name = lang.name(part["target"], "accusative")
    return Command("point", name) if name else None


def _point_control(lang: _Language, part: Part) -> Made:
    """ "show me the Save button". "show me the news" is no question about the screen."""
    made = _point(lang, part)
    return made if isinstance(made, Command) and has_kind(made.target) else None


def _back(lang: _Language, part: Part) -> Made:
    times = 2 if "twice" in part else int(_number(part["number"]))
    return [Command("goto", "back")] * times if times <= 20 else None


_NUMBER = "|".join(sorted(NUMBERS, key=len, reverse=True))
_GROUPS = {
    "T": "(?P<target>.+?)",
    "P": "(?P<place>.+?)",
    "X": "(?P<text>.+?)",
    "G": "(?P<text>.+)",
    "Q": f"(?P<quoted>{_HIDDEN})",
    "N": rf"(?P<number>\d+(?:[.,]\d+)?|{_NUMBER})",
    "S": f"(?P<site>{'|'.join(SITES)})",
    "W": "(?:(?P<word>@word) )?",
}
_SHORTCUTS = (
    *(
        (f"@{name}", Command("press", keys=keys))
        for name, keys in {
            "copy": ("mod", "c"),
            "paste": ("mod", "v"),
            "cut": ("mod", "x"),
            "undo": ("mod", "z"),
            "redo": _REDO,
            "select_all": ("mod", "a"),
            "new_tab": ("mod", "t"),
            "close_tab": ("mod", "w"),
            "next_tab": ("ctrl", "tab"),
            "previous_tab": ("ctrl", "shift", "tab"),
            "reload": ("mod", "r"),
        }.items()
    ),
    ("@save", Command("press", "Save", keys=("mod", "s"))),
    ("@back", Command("goto", "back")),
    ("@back (?:@N @times|(?P<twice>@twice))", _back),
    ("@forward", Command("goto", "forward")),
    ("@moment", Command("wait")),
    ("@T", _key_alone),
)
_HOW = r"(?: (?P<some>@some)| (?P<many>@many)| @N(?: (?:(?P<times>@times)|(?P<pages>@pages)))?)?"

# Languages with the verb in front. The first sentence that fits wins.
_RULES: tuple[tuple[str, Command | Callable[[_Language, Part], Made]], ...] = (
    *_SHORTCUTS,
    ("@close @the?@popup", Command("press", keys=("esc",))),
    ("@close @the?@window", Command("close")),
    ("@close @the?@window_of@T", _close),
    ("@close @T @window", _close),
    ("@close @T", _close),
    ("@minimize(?: @the?@window)?", Command("minimize")),
    ("@minimize @T(?: @window)?", _on("minimize")),
    ("@scroll_bottom(?: @of @T)?", _scroll_end("down", "bottom")),
    ("@scroll_top(?: @of @T)?", _scroll_end("up", "top")),
    ("@scroll_to @T", _scroll_to),
    *(
        (f"@scroll_{direction}{_HOW}(?: @scroll_in @T)?", _scroll(direction))
        for direction in ("left", "right", "up", "down")
    ),
    (f"@scroll{_HOW} @down", _scroll("down")),
    (f"@scroll{_HOW} @up", _scroll("up")),
    ("@scroll @T @down", _scroll("down")),
    ("@scroll @T @up", _scroll("up")),
    ("@wait @N ?@second", _wait(1)),
    ("@wait @N ?@minute", _wait(60)),
    ("@move @T @to @N(?: ?%| percent| prozent)?", _set_number),
    ("@drag @T @onto @P", _drag),
    ("@drag @T @over @P", _drag),
    ("@shift @T @onto @the?(?P<place>(?:.+ )?@folder(?: .+)?)", _drag),
    ("@double @T", _on("double_click")),
    ("@right @T", _on("right_click")),
    ("@click @T @N @times", _clicks),
    ("@click @T @twice", _on("double_click")),
    ("@click @T @once", _on("click")),
    ("@click @T @from @the?(?P<place>(?:.+ )?menu(?: .+)?)", _from_menu),
    ("@click @T", _on("click")),
    ("@press (?:(?P<twice>@twice)|@N ?@times) (?:@press_at)?@T", _press),
    ("@press (?:@press_at)?@T(?: (?:@N @times|(?P<twice>@twice)|@once))?", _press),
    ("@pick @T @from @the?(?P<place>(?:.+ )?menu(?: .+)?)", _from_menu),
    ("@pick @T @from @P", _pick_from),
    ("@pick @T", _on("click", on=True)),
    ("@set @T @to (?:@Q|@X)", _set),
    ("@turn_on @T", _toggle(True)),
    ("@turn_off @T", _toggle(False)),
    ("@turn @T @on", _toggle(True)),
    ("@turn @T @off", _toggle(False)),
    ("@flip @T", _toggle()),
    ("@check @the?@box(?: @for)? @T", _toggle(True)),
    ("@check @T @box", _toggle(True)),
    ("@tick @T(?: @box)?", _toggle(True)),
    ("@uncheck @the?@box(?: @for)? @T", _toggle(False)),
    ("@uncheck @T(?: @box)?", _toggle(False)),
    ("@switch @the?(?P<target>@mode)", _toggle(True)),
    ("@replace @T @with (?:@Q|@X)", _set),
    ("@fill @T @with (?:@Q|@X)", _set),
    ("@clear @T", _clear),
    ("(?:@type|@enter):? @Q(?: (?:@into|@in) @T)?", _type),
    ("(?:@type|@note):? @W@G @into @T", _type),
    ("(?:@type|@note|@enter):? @W@G (?:@into|@in) @T", _type_field),
    ("(?:@in|@into) @T,? (?:@type|@note|@enter):? @W(?:@Q|@X)", _type_field),
    ("@enter @W(?P<text>[\\d.,]+)", _type),
    ("@note:? @W@X", _write),
    ("@type:? @W@X", _type_free),
    ("(?:@search_web|@search) (?:@Q|@X) @search_at @S", _search()),
    ("@search (?:@search_at )?@S @for (?:@Q|@X)", _search()),
    ("@google (?:@Q|@X)", _search(SITES["google"])),
    ("@search_web (?:@Q|@X)", _search(WEB_SEARCH)),
    ("@search (?:@Q|@X) @web", _search(WEB_SEARCH)),
    ("(?:@search|@find) (?:@Q|@X) @here", _search(here=True)),
    ("@search @here @for (?:@Q|@X)", _search(here=True)),
    ("@search (?:@Q|@X)", _search()),
    ("(?:@switch|@goto) @the?@window_of@T", _on("switch")),
    ("(?:@switch|@goto) @T @window", _on("switch")),
    ("@bring @T @front", _on("switch")),
    ("@switch @T", _switch),
    ("@where_do @T", _point),
    ("@show_where @is @T", _point),
    ("@show_where @T(?: @is)?(?: @where_end)?", _point),
    ("@where @T(?: @where_end)?", _point),
    ("@show @T", _point_control),
    ("@goto @T", _go),
    ("@open @T", _open),
)

# German puts a part of the verb, or the whole verb, at the end.
_GERMAN = (
    ("klick(?:e|en sie)? @T an", _on("click")),
    ("@pick @T aus", _on("click", on=True)),
    ("@pick (?:aus|in|im) @P @T aus", _pick_from),
    ("ruf(?:e|en sie)? @T auf", _open),
    ("mach(?:e|en sie)? @T auf", _open),
    ("mach(?:e|en sie)? (?:@the)?@window zu", Command("close")),
    ("mach(?:e|en sie)? @T zu", _close),
    ("@enter @Q(?: @into @T)? ein", _type),
    ("@enter @W@G @into @T ein", _type),
    (r"@enter @into (?:@the)?(?P<target>(?:.+ |\w+)feld) @X ein", _type),
    ("@enter @W@X ein", _type_free),
    (
        "@where_do @T (?:andern|einstellen|finden|umstellen|einschalten|ausschalten|wechseln)",
        _point,
    ),
    ("auf @T (?:klicken|tippen)", _on("click")),
    ("auf @T doppelklicken", _on("double_click")),
    ("auf @T rechtsklicken", _on("right_click")),
    ("@T (?:anklicken|antippen)", _on("click")),
    ("@T auswahlen", _on("click", on=True)),
    ("@T (?:einschalten|anschalten|aktivieren|anmachen)", _toggle(True)),
    ("@T (?:ausschalten|abschalten|deaktivieren|ausmachen)", _toggle(False)),
    ("schalt(?:e|en sie)? (?:auf |in den |zum )(?P<target>@mode) um", _toggle(True)),
    ("schalt(?:e|en sie)? @T um", _toggle()),
    ("@T auf (?:@Q|@X) (?:setzen|stellen|andern)", _set),
    ("@T nach (?:unten|oben) scrollen", lambda lang, part: None),
    ("@Q(?: @into @T)? (?:eingeben|schreiben|eintippen|tippen)", _type),
    ("@W@G @into @T (?:eingeben|schreiben|eintippen|tippen)", _type_field),
    ("(?:im (?:internet|web|netz)|online) nach (?:@Q|@X) suchen", _search(WEB_SEARCH)),
    ("nach (?:@Q|@X) suchen", _search()),
    ("(?:zu|zum|zur) @T wechseln", _switch),
    ("(?:zu|zum|zur|auf|in die|ins) @T gehen", _go),
    ("(?:@the)?@window (?:schliessen|schließen|zumachen)", Command("close")),
    ("@T (?:schliessen|schließen|beenden|zumachen)", _close),
    ("(?:(?:@the)?@window )?minimieren", Command("minimize")),
    ("@T minimieren", _on("minimize")),
    ("@T (?:offnen|starten|aufrufen|aufmachen)", _open),
    ("@T drucken", _press),
)

_TURKISH_HOW = r"(?:(?P<some>@some) |(?P<many>@many) |@N (?:(?P<times>@times)|(?P<pages>@pages)) )?"
_TURKISH: tuple[tuple[str, Command | Callable[[_Language, Part], Made]], ...] = (
    *_SHORTCUTS,
    ("@popup @kapat", Command("press", keys=("esc",))),
    ("@window @close", Command("close")),
    ("@window @minimize", Command("minimize")),
    ("@T penceresini @minimize", _on("minimize")),
    ("@T @minimize", _on("minimize", "accusative")),
    ("(?:sayfada )?@bottom @go_down", _scroll_end("down", "bottom")),
    ("(?:sayfada )?@top @go_up", _scroll_end("up", "top")),
    ("@T @the_end @go_down", _scroll_end("down", "bottom")),
    ("@T @the_top @go_up", _scroll_end("up", "top")),
    ("@T kadar (?:(?:@down|@up) )?@scroll", _scroll_to),
    (f"(?:@T )??{_TURKISH_HOW}@down @go_down", _scroll("down")),
    (f"(?:@T )??{_TURKISH_HOW}@up @go_up", _scroll("up")),
    ("(?:@T )??@down (?:(?P<some>@some)|(?P<many>@many)) @go_down", _scroll("down")),
    ("(?:@T )??@up (?:(?P<some>@some)|(?P<many>@many)) @go_up", _scroll("up")),
    ("(?:@T )?@left @scroll", _scroll("left")),
    ("(?:@T )?@right_to @scroll", _scroll("right")),
    ("@scroll", Command("scroll", direction="down", amount=5)),
    ("@N @second @wait", _wait(1)),
    ("@N @minute @wait", _wait(60)),
    ("(?P<target>.+?[iu]) @P @over @drag", _drag),
    ("(?P<target>.+?[iu]) (?P<place>.+?[ae]) @drag", _drag),
    ("@T @double", _on("double_click", "dative")),
    ("@T @right", _on("right_click", "dative")),
    ("@T @N @times @click", _clicks),
    ("@T (?:@once )?@click", _on("click", "dative")),
    ("@T (?P<key>@key)(?: (?:@N @times|(?P<twice>@twice)|@once))? @press", _press),
    ("@T(?: (?:@N @times|(?P<twice>@twice)|@once))? @press", _press),
    ("(?P<place>.+?[dt][ae]n) @T @pick", _pick_from),
    ("@T @pick", _on("click", "accusative", on=True)),
    ("@T @unmark", _toggle(False, "genitive")),
    ("@T @enable", _toggle(True, "accusative")),
    ("@T @disable", _toggle(False, "accusative")),
    ("(?P<target>@toggles) @ac", _toggle(True, "accusative")),
    ("(?P<target>@toggles) @kapat", _toggle(False, "accusative")),
    ("(?P<target>.*(?:mod|tema)(?:una|a|ya|sina)) @switch", _toggle(True, "dative")),
    ("@T @flip", _toggle(None, "accusative")),
    ("@T @clear", _clear),
    ("@T (?:yuzde )?@N(?:'?[ae]|'?y[ae]|'?[iu]n[ae])? @level", _set_number),
    ("@T @Q @set", _set),
    (r"(?P<target>.+[iu]) (?P<text>\S+?(?: \S+?)??) @set", _set),
    ("(?:@T )?@Q (?:@type|@enter)", _type),
    (r"(?P<target>(?:.+? )?@field) @X (?:@type|@enter)", _type),
    (r"(?P<target>.+?'y?[ae]) @X (?:@type|@enter)", _type),
    ("@W@X @type", _type_free),
    ("@type: (?:@Q|@X)", _type),
    (r"(?P<text>[\d.,]+) @enter", _type),
    ("@web (?:@Q|@X) @search", _search(WEB_SEARCH)),
    (r"@S'?[dt][ae] (?:@Q|@X) @search", _search()),
    ("@here (?:@Q|@X) @search", _search(here=True)),
    ("(?:@Q|@X) @search", _search()),
    ("@T @to_window @switch", _on("switch")),
    ("@T @switch", _switch),
    ("@T @front", _on("switch", "accusative")),
    ("@T @place @show", _on("point", "genitive")),
    ("@T @where", _on("point")),
    ("@T @where_do", _point),
    ("@T @show", _point_control),
    ("@T penceresini @close", _close),
    ("@T @close", _close),
    ("@T @quit", lambda lang, part: _close(lang, {**part, "case": "ablative"})),
    ("@T @goto", _go),
    ("@T @open", _open),
)

_ARABIC: tuple[tuple[str, Command | Callable[[_Language, Part], Made]], ...] = (
    ("@open @T", _open),
    ("@double @T", _on("double_click")),
    ("@right @T", _on("right_click")),
    ("@press @T", _press),
    ("@click @T", _on("click")),
    ("@type:? @Q", _type),
    ("@type:? @X", _type_free),
    ("@turn_on @T", _toggle(True)),
    ("@turn_off @T", _toggle(False)),
    ("@scroll_down", _scroll("down")),
    ("@scroll_up", _scroll("up")),
    ("@where @T", _point),
)

_JA_HOW = r"(?:(?P<some>@some)|(?P<many>@many)|@N(?:(?P<times>回)|(?P<pages>ページ|画面))?)?"
_JAPANESE: tuple[tuple[str, Command | Callable[[_Language, Part], Made]], ...] = (
    *(
        (f"@{name}", Command("press", keys=keys))
        for name, keys in {
            "copy": ("mod", "c"),
            "paste": ("mod", "v"),
            "cut": ("mod", "x"),
            "undo": ("mod", "z"),
            "redo": _REDO,
            "select_all": ("mod", "a"),
            "new_tab": ("mod", "t"),
            "close_tab": ("mod", "w"),
            "next_tab": ("ctrl", "tab"),
            "previous_tab": ("ctrl", "shift", "tab"),
            "reload": ("mod", "r"),
        }.items()
    ),
    ("@save", Command("press", "Save", keys=("mod", "s"))),
    ("@back", Command("goto", "back")),
    ("@N回@go_back", _back),
    ("@forward", Command("goto", "forward")),
    ("@moment", Command("wait")),
    ("@T", _key_alone),
    ("@popupを@close", Command("press", keys=("esc",))),
    ("@windowを@close", Command("close")),
    ("@Tの@windowを@close", _close),
    ("@windowを@minimize", Command("minimize")),
    ("@minimize", Command("minimize")),
    ("@Tを@minimize", _on("minimize")),
    ("(?:@scroll_areaの)?@bottom(?:まで)?@scroll_move", _scroll_end("down", "bottom")),
    ("@Tの@bottom(?:まで)?@scroll_move", _scroll_end("down", "bottom")),
    ("(?:@scroll_areaの)?@top(?:まで)?@scroll_move", _scroll_end("up", "top")),
    ("@Tの@top(?:まで)?@scroll_move", _scroll_end("up", "top")),
    ("@Tまで(?:(?:下|上)(?:に|へ))?@scroll", _scroll_to),
    *(
        (rf"(?:@scroll_area(?:を|で))?{_JA_HOW}{word}(?:に|へ)?@scroll", _scroll(direction))
        for word, direction in (("下", "down"), ("上", "up"), ("左", "left"), ("右", "right"))
    ),
    *(
        (rf"(?:@scroll_area(?:を|で))?{word}(?:に|へ)?{_JA_HOW}@scroll", _scroll(direction))
        for word, direction in (("下", "down"), ("上", "up"), ("左", "left"), ("右", "right"))
    ),
    *(
        (rf"@T(?:を|で){_JA_HOW}{word}(?:に|へ)?@scroll", _scroll(direction))
        for word, direction in (("下", "down"), ("上", "up"), ("左", "left"), ("右", "right"))
    ),
    *(
        (rf"@T(?:を|で){word}(?:に|へ)?{_JA_HOW}@scroll", _scroll(direction))
        for word, direction in (("下", "down"), ("上", "up"), ("左", "left"), ("右", "right"))
    ),
    ("@scroll", Command("scroll", direction="down", amount=5)),
    ("@N秒@wait", _wait(1)),
    ("@N分@wait", _wait(60)),
    ("(?P<place>.+?メニュー)(?:の|から)@Tを(?:@click|@pick)", _from_menu),
    ("@Tを@double", _on("double_click")),
    ("@Tを@right", _on("right_click")),
    ("@Tを@N回@click", _clicks),
    ("@Tを@click", _on("click")),
    ("@Tを@pick", _on("click", on=True)),
    ("@T ?(?P<key>@key)を(?:@N回)?@press", _press),
    ("@Tを(?:@N回)?@press", _press),
    ("@Tを@turn_on", _toggle(True)),
    ("@Tを@turn_off", _toggle(False)),
    ("@Tに ?@Q ?(?:と|を)?(?:@type|@note|@enter|@put)", _type),
    ("@Q ?(?:と|を)?(?:@type|@note|@enter)", _type),
    ("(?P<target>.+?@field)に@X(?:と|を)(?:@type|@note|@enter|@put)", _type),
    ("@X(?:と|を)@type", _type_free),
    ("@Xと@note", _write),
    ("@webで(?:@Q|@X)を@search", _search(WEB_SEARCH)),
    ("@Sで(?:@Q|@X)を@search", _search()),
    ("@hereで(?:@Q|@X)を@search", _search(here=True)),
    ("(?:@Q|@X)を@search", _search()),
    ("(?P<target>.+?タブ)に@switch", _on("click")),
    ("@T(?:ウィンドウ|アプリ)?に@switch", _on("switch")),
    (r"@Tはどこで(?:変え|変更|設定|見|開|オン|オフ|切り替え)\w*", _point),
    ("@Tはどこ(?:に(?:ありますか|ある|表示されていま?すか)?)?(?:ですか)?", _point),
    ("@Tの場所を(?:@show|@tell)", _point),
    ("@Tがどこにあるか(?:@show|@tell)", _point),
    ("@Tを@point_verb", _point),
    ("(?P<target>.+?@control)を@show", _point),
    ("@Tを@close", _close),
    ("@T(?:に|へ)@goto", _go),
    ("@Tを@open", _open),
)

_ZH_HOW = r"(?:(?P<some>@some)|(?P<many>@many)|@N ?(?:(?P<times>次|下)|(?P<pages>页|屏))?)?"
_ZH_WAYS = (("下", "down"), ("上", "up"), ("左", "left"), ("右", "right"))
# Simplified Chinese: the verb first and no spaces, so " ?" allows "点击 确定" as well.
_CHINESE: tuple[tuple[str, Command | Callable[[_Language, Part], Made]], ...] = (
    *(
        (f"@{name}", Command("press", keys=keys))
        for name, keys in {
            "copy": ("mod", "c"),
            "paste": ("mod", "v"),
            "cut": ("mod", "x"),
            "undo": ("mod", "z"),
            "redo": _REDO,
            "select_all": ("mod", "a"),
            "new_tab": ("mod", "t"),
            "close_tab": ("mod", "w"),
            "next_tab": ("ctrl", "tab"),
            "previous_tab": ("ctrl", "shift", "tab"),
            "reload": ("mod", "r"),
        }.items()
    ),
    ("@save", Command("press", "Save", keys=("mod", "s"))),
    ("@back", Command("goto", "back")),
    ("@go_back ?@N ?次", _back),
    ("@forward", Command("goto", "forward")),
    ("@moment", Command("wait")),
    ("@T", _key_alone),
    ("@close ?@popup", Command("press", keys=("esc",))),
    ("@close ?@window", Command("close")),
    ("@scroll_move ?到 ?(?:@scroll_area的?)?@bottom", _scroll_end("down", "bottom")),
    ("@scroll_move ?到 ?@T的@bottom", _scroll_end("down", "bottom")),
    ("@scroll_move ?到 ?(?:@scroll_area的?)?@top", _scroll_end("up", "top")),
    ("@scroll_move ?到 ?@T的@top", _scroll_end("up", "top")),
    ("@scroll_move ?到 ?@T", _scroll_to),
    *((rf"(?P<some>@some)(?:向|往)?{word}@scroll", _scroll(way)) for word, way in _ZH_WAYS),
    *((rf"(?:向|往)?{word}@scroll{_ZH_HOW}", _scroll(way)) for word, way in _ZH_WAYS),
    *(
        (rf"在 ?@T ?(?:中|里|内)?(?:向|往)?{word}@scroll{_ZH_HOW}", _scroll(way))
        for word, way in _ZH_WAYS
    ),
    ("@scroll", Command("scroll", direction="down", amount=5)),
    ("@wait ?@N ?秒钟?", _wait(1)),
    ("@wait ?@N ?分钟", _wait(60)),
    ("@double ?@T", _on("double_click")),
    ("@right ?@T", _on("right_click")),
    ("@click ?@T ?@N ?(?:次|遍)", _clicks_more),
    ("@click ?@T", _on("click")),
    ("@pick ?@T", _on("click", on=True)),
    ("@press ?@T ?@N ?(?:次|下|遍)", _press),
    ("@press ?@N ?(?:次|下) ?@T", _press),
    ("@press ?@T", _press),
    ("@turn_on ?@T", _toggle(True)),
    ("@turn_off ?@T", _toggle(False)),
    ("在 ?@T ?(?:中|里|内)? ?@type ?@Q", _type),
    ("在 ?(?P<target>.+?@field) ?(?:中|里|内)? ?@type ?@X", _type),
    ("@type ?@Q", _type),
    ("@type ?@X", _type_free),
    # After 写 Chinese describes the text ("写一段自我介绍"), so only quoted text is typed.
    ("@note ?@Q", _type),
    ("@switch ?(?P<target>.+?标签页?)", _on("click")),
    ("@switch ?@T", _switch),
    ("@close ?@T", _close),
    ("@goto ?@T", _go),
    ("@open ?@T", _open),
)


_HINDI_HOW = r"(?:(?P<some>@some) |(?P<many>@many) |@N (?:(?P<times>@times)|(?P<pages>@pages)) )?"
_HINDI: tuple[tuple[str, Command | Callable[[_Language, Part], Made]], ...] = (
    *_SHORTCUTS,
    ("@popup @close", Command("press", keys=("esc",))),
    ("@window @close", Command("close")),
    ("@T विंडो @close", _close),
    ("@window @minimize", Command("minimize")),
    ("@T (?:विंडो )?@minimize", _on("minimize")),
    ("(?:@scroll_area (?:के|में) )?@bottom (?:तक )?@scroll_move", _scroll_end("down", "bottom")),
    ("@T के @bottom (?:तक )?@scroll_move", _scroll_end("down", "bottom")),
    ("(?:@scroll_area (?:के|में) )?@top (?:तक )?@scroll_move", _scroll_end("up", "top")),
    ("@T के @top (?:तक )?@scroll_move", _scroll_end("up", "top")),
    ("@T तक (?:(?:@down|@up) )?@scroll", _scroll_to),
    *(
        (rf"(?:@scroll_area (?:में|को) )?{_HINDI_HOW}@{word} @scroll", _scroll(direction))
        for word, direction in (
            ("down", "down"),
            ("up", "up"),
            ("left", "left"),
            ("right_to", "right"),
        )
    ),
    *(
        (rf"(?:@scroll_area (?:में|को) )?@{word} {_HINDI_HOW}@scroll", _scroll(direction))
        for word, direction in (
            ("down", "down"),
            ("up", "up"),
            ("left", "left"),
            ("right_to", "right"),
        )
    ),
    *(
        (rf"@T (?:में|को) {_HINDI_HOW}@{word} @scroll", _scroll(direction))
        for word, direction in (
            ("down", "down"),
            ("up", "up"),
            ("left", "left"),
            ("right_to", "right"),
        )
    ),
    *(
        (rf"@T (?:में|को) @{word} {_HINDI_HOW}@scroll", _scroll(direction))
        for word, direction in (
            ("down", "down"),
            ("up", "up"),
            ("left", "left"),
            ("right_to", "right"),
        )
    ),
    ("@scroll", Command("scroll", direction="down", amount=5)),
    ("@N @second @wait", _wait(1)),
    ("@N @minute @wait", _wait(60)),
    ("(?P<place>.+? (?:मेनू|मेन्यू)) (?:में|से) @T(?: (?:पर|को))? (?:@click|@pick)", _from_menu),
    ("@T(?: (?:पर|को))? @double", _on("double_click")),
    ("@T(?: (?:पर|को))? @right", _on("right_click")),
    ("@T(?: (?:पर|को))? @N @times @click", _clicks),
    ("@T(?: (?:पर|को))? @twice @click", _on("double_click")),
    ("@T(?: (?:पर|को))? @click", _on("click")),
    ("@T(?: को)? @pick", _on("click", on=True)),
    ("@T (?P<key>@key)(?: को)? (?:@N @times |(?P<twice>@twice) )?@press", _press),
    ("@T(?: को)? (?:@N @times |(?P<twice>@twice) )?@press", _press),
    ("@T(?: को)? @turn_on", _toggle(True)),
    ("@T(?: को)? @turn_off", _toggle(False)),
    ("(?P<target>@toggles)(?: को)? @band", _toggle(False)),
    ("@T(?: को)? @clear", _clear),
    (r"@T (?:कहाँ|कहां) से (?:बदल|खोल|देख|सेट|ऑन|ऑफ)\S*", _point),
    ("@T (?:कहाँ|कहां)(?: (?:है|हैं|स्थित है))?", _point),
    ("@T(?: को)? @point_verb", _point),
    ("@T(?: को)? @show", _point_control),
    ("@T(?: को)? @N(?: ?%| प्रतिशत| परसेंट)?(?: पर)? @set", _set_number),
    ("@T(?: को)? (?:@Q|@X)(?: (?:पर|में))? @set", _set),
    ("@T में @Q (?:@type|@note|@enter)", _type),
    ("(?P<target>.+?@field) में @X (?:@type|@note|@enter)", _type),
    ("@Q (?:@type|@note|@enter)", _type),
    ("@X @type", _type_free),
    ("@X @note", _write),
    ("@web (?:पर|में) (?:@Q|@X) @search", _search(WEB_SEARCH)),
    ("@S (?:पर|में) (?:@Q|@X) @search", _search()),
    ("@here (?:@Q|@X) @search", _search(here=True)),
    ("(?:@Q|@X)(?: को)? @search", _search()),
    ("(?P<target>.+? टैब) (?:पर|में) @switch", _on("click")),
    ("@T(?: विंडो| ऐप)? (?:पर|में) @switch", _switch),
    ("@T(?: को)? @close", _close),
    ("@T (?:पर|में) @goto", _go),
    ("@T(?: को)? @open", _open),
)

_BN_CASE = r"(?:-(?:এ|তে|য়|কে)| (?:এ|তে|উপর|উপরে))"
_BENGALI_HOW = r"(?:(?P<some>@some) |(?P<many>@many) |@N (?:(?P<times>@times)|(?P<pages>@pages)) )?"
_BENGALI: tuple[tuple[str, Command | Callable[[_Language, Part], Made]], ...] = (
    *_SHORTCUTS,
    ("@popup @close", Command("press", keys=("esc",))),
    ("@window @close", Command("close")),
    ("@T উইন্ডো(?:টি|টা)? @close", _close),
    ("@window @minimize", Command("minimize")),
    ("@T (?:উইন্ডো(?:টি|টা)? )?@minimize", _on("minimize")),
    (
        "(?:@scroll_area(?:ের|র|এর) )?@bottom (?:পর্যন্ত )?@scroll_move",
        _scroll_end("down", "bottom"),
    ),
    ("@T(?:ের|এর|-এর) @bottom (?:পর্যন্ত )?@scroll_move", _scroll_end("down", "bottom")),
    ("(?:@scroll_area(?:ের|র|এর) )?@top (?:পর্যন্ত )?@scroll_move", _scroll_end("up", "top")),
    ("@T(?:ের|এর|-এর) @top (?:পর্যন্ত )?@scroll_move", _scroll_end("up", "top")),
    ("@T পর্যন্ত (?:(?:@down|@up) )?@scroll", _scroll_to),
    *(
        (rf"(?:@scroll_area(?:ে|-এ| এ) )?{_BENGALI_HOW}@{word} @scroll", _scroll(direction))
        for word, direction in (
            ("down", "down"),
            ("up", "up"),
            ("left", "left"),
            ("right_to", "right"),
        )
    ),
    *(
        (rf"(?:@scroll_area(?:ে|-এ| এ) )?@{word} {_BENGALI_HOW}@scroll", _scroll(direction))
        for word, direction in (
            ("down", "down"),
            ("up", "up"),
            ("left", "left"),
            ("right_to", "right"),
        )
    ),
    *(
        (rf"@T(?:{_BN_CASE})? {_BENGALI_HOW}@{word} @scroll", _scroll(direction))
        for word, direction in (
            ("down", "down"),
            ("up", "up"),
            ("left", "left"),
            ("right_to", "right"),
        )
    ),
    *(
        (rf"@T(?:{_BN_CASE})? @{word} {_BENGALI_HOW}@scroll", _scroll(direction))
        for word, direction in (
            ("down", "down"),
            ("up", "up"),
            ("left", "left"),
            ("right_to", "right"),
        )
    ),
    ("@scroll", Command("scroll", direction="down", amount=5)),
    ("@N @second @wait", _wait(1)),
    ("@N @minute @wait", _wait(60)),
    (
        f"(?P<place>.+? (?:মেনু|মেন্যু)) থেকে @T(?:{_BN_CASE})? (?:@click|@pick)",
        _from_menu,
    ),
    (f"@T(?:{_BN_CASE})? @double", _on("double_click")),
    (f"@T(?:{_BN_CASE})? @right", _on("right_click")),
    (f"@T(?:{_BN_CASE})? @N @times @click", _clicks),
    (f"@T(?:{_BN_CASE})? @twice @click", _on("double_click")),
    (f"@T(?:{_BN_CASE})? @click", _on("click")),
    ("@T(?:-কে)? @pick", _on("click", on=True)),
    ("@T (?P<key>@key)(?:টি|টা)? (?:@N @times |(?P<twice>@twice) )?@press", _press),
    ("@T (?:@N @times |(?P<twice>@twice) )?@press", _press),
    ("@T @turn_on", _toggle(True)),
    ("@T @turn_off", _toggle(False)),
    ("(?P<target>@toggles) @bondho", _toggle(False)),
    ("@T @clear", _clear),
    ("@T @N(?: ?%| শতাংশ| পার্সেন্ট)?(?:ে|-এ| এ)? @set", _set_number),
    ("@T (?:@Q|@X)(?:ে|-এ| এ)? @set", _set),
    (f"@T(?:{_BN_CASE}| মধ্যে)? @Q (?:@type|@note|@enter)", _type),
    (f"(?P<target>.+?@field)(?:{_BN_CASE}| মধ্যে)? @X (?:@type|@note|@enter)", _type),
    ("@Q (?:@type|@note|@enter)", _type),
    ("@X @type", _type_free),
    ("@X @note", _write),
    ("@web(?:ে|-এ| এ) (?:@Q|@X) @search", _search(WEB_SEARCH)),
    ("@S(?:-এ| এ) (?:@Q|@X) @search", _search()),
    ("@here (?:@Q|@X) @search", _search(here=True)),
    ("(?:@Q|@X) @search", _search()),
    ("(?P<target>.+? ট্যাব(?:ে)?) @switch", _on("click")),
    (f"@T(?: উইন্ডো| অ্যাপ)?(?:{_BN_CASE})? @switch", _switch),
    (r"@T কোথায় (?:পরিবর্তন|বদল|খোল|দেখ|সেট)\S*(?: \S+)?", _point),
    ("@T কোথায়(?: আছে)?", _point),
    ("@T @point_verb", _point),
    ("@T @show", _point_control),
    ("@T @close", _close),
    (f"@T(?:{_BN_CASE}) @goto", _go),
    ("@T @open", _open),
)

# Kiswahili puts numbers after the noun ("sekunde 3", "mara 3") and "wapi" after the subject.
_SWAHILI: tuple[tuple[str, Command | Callable[[_Language, Part], Made]], ...] = (
    ("@wait @second @N", _wait(1)),
    ("@wait @minute @N", _wait(60)),
    ("@click @T @times @N", _clicks),
    ("@press @T @times @N", _press),
    ("@back @times @N", _back),
    *(
        (
            f"@scroll_{direction} (?:(?P<times>@times)|(?P<pages>@pages)) @N(?: @scroll_in @T)?",
            _scroll(direction),
        )
        for direction in ("left", "right", "up", "down")
    ),
    ("@click @T @from (?P<place>(?:.+ )?menyu(?: .+)?)", _from_menu),
    ("@pick @T @from (?P<place>(?:.+ )?menyu(?: .+)?)", _from_menu),
    ("@T @where_is(?: @where_end)?", _point),
)


@cache
def _language(code: str) -> _Language:
    return _Language(code)


def warm() -> None:
    """Compile the sentences of every language, which the first parse() does otherwise."""
    for code in LANGUAGES:
        _language(code)


def _hide_quotes(text: str) -> tuple[str, list[str]]:
    """Replace every quoted text with one character, so that nothing inside it is read."""
    straight = text.translate(_STRAIGHT)
    hidden, quotes, end = "", [], 0
    for found in _QUOTE.finditer(straight):
        hidden += text[end : found.start()] + chr(0xE000 + len(quotes))
        value = text[found.start() + 1 : found.end() - 1]
        # Japanese corner quotes delimit literal text, including spaces meant for typing.
        quotes.append(value if found[0][0] in "「『" else value.strip())
        end = found.end()
    return hidden + text[end:], quotes


def _leftover(step: Command) -> int:
    return len(step.text + step.to) + (0 if step.action == "goto" else len(step.target))


def parse(text: str) -> list[Command] | None:
    """The commands of a request, or None when a model should read it."""
    if re.search(f"{_HIDDEN}|{_SIGN}", text):
        return None  # an icon font uses the characters that stand for hidden text here
    hidden, quotes = _hide_quotes(unicodedata.normalize("NFC", text).strip())
    if not hidden or len(hidden) > 500 or re.search(r"[\"\n「」『』]", hidden):
        return None
    hidden = re.sub(r"\s+", " ", hidden)
    hidden = _KEY_SIGN.sub(lambda sign: sign[0][:-1] + chr(0xF000 + ord(sign[1])), hidden)
    folds: dict[str, str] = {}
    by_code = {
        code: steps
        for code in LANGUAGES
        if (steps := _language(code).fresh(folds, quotes).steps(hidden))
    }
    if not by_code:
        return None
    if "ja" in by_code and _JA_KANA.search(hidden):
        steps = by_code["ja"]
    elif "zh" in by_code:
        # Chinese characters without kana, maybe with Latin words. Japanese written only in kanji
        # can parse too: when the two read it differently, a model decides.
        if "ja" in by_code and by_code["ja"] != by_code["zh"]:
            return None
        steps = by_code["zh"]
    else:
        # "Busca" is Spanish and Portuguese. Pick the language leaving the fewest words over.
        steps = min(by_code.values(), key=lambda steps: sum(map(_leftover, steps)))

    def show(value: str) -> str:
        value = re.sub(_HIDDEN, lambda char: quotes[ord(char[0]) - 0xE000], value)
        return value.translate(_SHOW_SIGNS)

    shown = []
    for step in steps:
        step = replace(step, target=show(step.target), text=show(step.text), to=show(step.to))
        if step.action == "goto" and "{}" in step.target:
            step = Command("goto", step.target.format(quote_plus(step.text)))
        shown.append(step)
    return shown
