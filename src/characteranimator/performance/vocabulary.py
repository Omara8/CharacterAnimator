"""The English words and sayings that give a phrase its meaning.

This is data for `meaning.py`. To teach the character a new expression, add it to a pattern here.
Patterns see lower-case text without punctuation, with `$250` as `250 dollars` and `50%` as
`50 percent`. Each one has to match whole words.
"""

from dataclasses import dataclass
from enum import StrEnum


class Meaning(StrEnum):
    BIG = "big"
    ALL = "all"
    HALF = "half"
    SMALL = "small"
    RANGE = "range"
    AMOUNT = "amount"
    MONEY = "money"
    FIRST = "first"
    SECOND = "second"
    THIRD = "third"
    GIVE = "give"
    TAKE = "take"
    NO = "no"
    YES = "yes"
    GOOD = "good"
    WAIT = "wait"
    QUESTION = "question"
    UNSURE = "unsure"
    YOU = "you"
    ME = "me"
    GREET = "greet"
    LOOK = "look"
    HEAR = "hear"
    THINK = "think"
    IDEA = "idea"
    WRONG = "wrong"
    STRONG = "strong"
    CONTRAST = "contrast"
    TOTAL = "total"
    TOGETHER = "together"
    RISE = "rise"
    FALL = "fall"
    BEHIND = "behind"
    NEXT = "next"
    SUDDEN = "sudden"
    GO = "go"
    MAKE = "make"
    EXPLAIN = "explain"
    PRESENT = "present"
    BEAT = "beat"
    TAG = "tag"  # not a meaning: the script itself asks for the move


@dataclass(frozen=True)
class Rule:
    """The body arrives on the group called `hit`, or on the first word when there is none.

    A group called `second` marks the other half of a comparison.
    """

    meaning: Meaning
    weight: float  # 1 = always worth acting out; below 0.5 = only when nothing else is near
    pattern: str


_TENS = "twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety"
_COUNTING = (
    "zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|"
    rf"fifteen|sixteen|seventeen|eighteen|nineteen|(?:{_TENS})(?:-\w+)?"
)
_NUMBER = rf"(?:\d[\d.,]*|{_COUNTING})"
_LARGE = "hundred|thousand|million|billion|trillion"
_AMOUNT = rf"{_NUMBER}(?: (?:{_NUMBER}|{_LARGE}|dollars|percent|point|and))*"
_MEASURE = (
    "percent|dollars|euros|pounds|times|years?|months|weeks|days|hours|minutes|miles|"
    "kilometers|people|stars|points|degrees|grams"
)
_SPAN = "years?|months?|weeks?|days?|hours?"

M = Meaning
RULES: tuple[Rule, ...] = (
    # Numbers
    Rule(M.RANGE, 1.0, rf"between (?P<hit>{_AMOUNT}) (?:and|to) -?(?P<second>{_NUMBER})"),
    Rule(M.RANGE, 1.0, rf"(?P<hit>{_AMOUNT}) (?:to|up to|versus|vs) -?(?P<second>{_NUMBER})"),
    Rule(M.RANGE, 1.0, r"(?P<hit>\d+) ?-(?P<second>\d+)"),
    Rule(M.HALF, 0.95, r"half(?:way)?|(?:50|fifty) percent|fifty-fifty|split\w*|divid\w+"),
    Rule(M.HALF, 0.8, r"(?:a|their|its|his|her|your|my) cut|cut(?:ting|s)?(?: (?:it|the|them))?"),
    Rule(M.AMOUNT, 0.7, rf"{_AMOUNT} (?:{_LARGE})(?: (?:{_LARGE}|dollars))*"),
    Rule(M.AMOUNT, 0.5, rf"{_AMOUNT} (?:{_MEASURE})"),
    Rule(M.NO, 0.8, r"zero(?: percent| dollars)?|0 (?:percent|dollars)"),
    Rule(M.MONEY, 0.7, r"money|cash|expensive|prices?|pric(?:ey|ing)|salary|wealthy|rich"),
    Rule(M.MONEY, 0.6, r"budgets?|costs?|dollars|financ\w+|invest\w*|fees?|revenue|afford\w*"),
    Rule(M.FIRST, 0.9, r"first(?:ly| of all)|(?:number|step|reason|part|tip|rule) (?:one|1)"),
    Rule(M.FIRST, 0.85, r"first (?:thing|problem|reason|step|point|issue|rule|tip|question)"),
    Rule(M.FIRST, 0.8, r"^(?:(?:so|and|now|but|okay|well) )?first"),
    Rule(M.SECOND, 0.9, r"secondly|(?:number|step|reason|part|tip|rule) (?:two|2)"),
    Rule(M.SECOND, 0.85, r"second (?:thing|problem|reason|step|point|issue|rule|tip|question)"),
    Rule(M.SECOND, 0.8, r"^(?:(?:so|and|now|but|okay|well) )?second"),
    Rule(M.THIRD, 0.9, r"thirdly|(?:number|step|reason|part|tip|rule) (?:three|3)"),
    Rule(M.THIRD, 0.85, r"third (?:thing|problem|reason|step|point|issue|rule|tip|question)"),
    Rule(M.THIRD, 0.8, r"^(?:(?:so|and|now|but|okay|well) )?third"),
    # Size and direction
    Rule(M.BIG, 0.85, r"biggest|huge\w*|massive\w*|enormous|giant|gigantic|epic|colossal"),
    Rule(M.BIG, 0.7, r"big(?:ger)?|large\w*|vast|millions|billions|thousands|tons of|so much"),
    Rule(M.ALL, 0.8, r"every(?:thing|one|body|where)|every single|entire(?:ly)?|the whole"),
    Rule(M.ALL, 0.65, r"every|all|always|anywhere|complete(?:ly)?|worldwide"),
    Rule(M.SMALL, 0.8, r"tiny|little|barely|small(?:er|est)?|slight(?:ly)?|niche|minor"),
    Rule(M.SMALL, 0.7, r"only|a bit|a few|cheap(?:er)?|less than|a pinch|simple|narrow"),
    Rule(M.RISE, 0.75, r"grow\w*|grew|increas\w*|rais(?:e|es|ed|ing)|r[io]se|rising|climb\w*"),
    Rule(M.RISE, 0.65, r"higher|improv\w*|upgrad\w*|gross(?:es|ed|ing)?|boost\w*|went up|go up"),
    Rule(M.RISE, 0.45, r"more|better|above|over (?:a|\d+)"),
    Rule(M.FALL, 0.8, r"drop(?:s|ped|ping)?|fall(?:s|ing)?|fell|crash\w*|collaps\w*|declin\w*"),
    Rule(M.FALL, 0.75, r"los(?:e|es|ing|s|t)|g[ia]ve up|giving up|(?:go|goes|going|went) down"),
    Rule(M.FALL, 0.6, r"less|lower(?:ed|s)?|(?:come|comes|came) down|downhill|under|below"),
    Rule(M.GO, 0.7, r"walk(?:ed|ing)?|ran|drove|driv(?:e|ing)|travel\w*|head(?:ed|ing) \w+"),
    Rule(M.GO, 0.6, r"went|arriv\w*|mov(?:ed|ing)|left (?:the|for|home)|came (?:in|back|home)"),
    Rule(M.GO, 0.6, r"go(?:es|ing)? (?:into|through|across|around|back|out|home)|released|across"),
    Rule(M.BEHIND, 0.8, rf"behind|(?:{_SPAN}) ago|used to|back (?:then|when|in)|before that"),
    Rule(M.BEHIND, 0.65, r"yesterday|last (?:year|month|week|night|time)|previous(?:ly)?|history"),
    Rule(M.NEXT, 0.7, r"after (?:that|this)|and then|next|from there|step by step|over time"),
    Rule(M.NEXT, 0.5, r"then|later|eventually|finally|continu\w*|keeps? \w+ing|after"),
    Rule(M.SUDDEN, 0.85, r"sudden(?:ly)?|all of a sudden|instant(?:ly)?|boom|bang|explo\w+"),
    Rule(M.SUDDEN, 0.7, r"immediate(?:ly)?|right away|out of nowhere|quick(?:ly)?|fast(?:er)?"),
    # Judging
    Rule(M.WRONG, 0.95, r"wrong|mistakes?|fail(?:s|ed|ure|ing)?|false|disasters?|disappoint\w*"),
    Rule(M.WRONG, 0.95, r"(?:a|the|another) (?P<hit>lie)"),
    Rule(M.WRONG, 0.8, r"broken?|broke down|bad(?:ly)?|worse|useless|fake|lied|annoying"),
    Rule(M.STRONG, 0.95, r"terribl[ey]|awful|worst|hate[ds]?|ridiculous\w*|horribl[ey]|insane"),
    Rule(M.STRONG, 0.85, r"absolute(?:ly)?|mismanage\w*|ruin\w*|destroy\w*|never ever|seriously"),
    Rule(M.STRONG, 0.65, r"must(?! be| have)|ha(?:ve|s) to|needs? to|crucial|important|critical"),
    Rule(M.GOOD, 0.85, r"lov(?:e|ed|es)|amazing|brilliant|fantastic|perfect(?:ly)?|awesome"),
    Rule(M.GOOD, 0.75, r"great|excellent|favou?rite|beautiful\w*|delicious|incredible|recommend"),
    Rule(M.GOOD, 0.7, r"best|impress\w*|good|nice|happy|proud|success\w*"),
    Rule(M.YES, 0.8, r"exactly|definitely|of course|certainly|agreed?|makes? sense|correct"),
    Rule(M.YES, 0.65, r"yes|yeah|true|indeed|sure|guaranteed?|works? (?:perfectly|well|great)"),
    Rule(M.NO, 0.85, r"never|nothing|nobody|no one|none|cannot|can't|won't|impossible|no way"),
    Rule(M.NO, 0.7, r"not|no|without|\w+n't"),
    Rule(M.WAIT, 0.85, r"wait|hold on|stop(?:s|ped)?|hang on|careful(?:ly)?|warning|pause|avoid"),
    Rule(
        M.UNSURE,
        0.85,
        r"i (?:don't|didn't) know|no idea|not sure|who knows|it depends|mixed feelings",
    ),
    Rule(M.UNSURE, 0.7, r"not (?:bad|great|terrible|perfect)|so-so|(?:i )?doubt(?:ful)?"),
    Rule(M.UNSURE, 0.6, r"maybe|perhaps|probably|might|whatever|somehow|or not|supposedly"),
    # Hands on things
    Rule(M.GIVE, 0.9, r"(?P<hit>pay|give|gave|giving|hand|return)(?: \w+)? back|pay(?:ing)? for"),
    Rule(
        M.GIVE, 0.75, r"giv(?:e|es|en|ing)|gave|spend\w*|spent|pa(?:ys?|id)|offer\w*|shar(?:e|ed)"
    ),
    Rule(M.GIVE, 0.6, r"send\w*|sent|deliver\w*|sell\w*|sold|hand(?:s|ed) \w+"),
    Rule(M.TAKE, 0.8, r"leaves (?:\w+ ){1,4}with|earn\w*|profits?|stol?e(?:n)?|steal\w*"),
    Rule(M.TAKE, 0.65, r"tak(?:es?|ing)|took|keeps?(?= the| all| it)|kept|gets? back|won|w[io]ns?"),
    Rule(M.TAKE, 0.55, r"buy\w*|bought|receiv\w*|collect\w*|grab\w*|got (?:a|the|my|it)"),
    Rule(
        M.MAKE,
        0.7,
        r"buil[dt]\w*|creat(?:e|ed|es|ing)|mix(?:es|ing)?|stir\w*|install\w*|assembl\w*",
    ),
    Rule(M.MAKE, 0.6, r"put|plac(?:e|ed|ing)|click|press|pour|cook\w*|bak(?:e|ed|ing)|set up"),
    Rule(M.MAKE, 0.55, r"ma(?:ke|kes|de|king) (?:an?|it|my|your|our)|design\w*|fix\w*"),
    Rule(M.MAKE, 0.55, r"open(?:ed|s)? (?:the|it|your|up)|turn(?:ed)? (?:it )?(?:on|off)"),
    Rule(M.TOGETHER, 0.75, r"together|connect\w*|combin\w*|join\w*|each other|merg\w*|team"),
    Rule(M.TOGETHER, 0.6, r"friends?|both|met|partners?|same|attach\w*"),
    # Senses and thoughts
    Rule(
        M.LOOK,
        0.8,
        r"take a look|look(?:s|ed|ing)? (?:at|for|around|here|closely|into)|first look|watch\w*",
    ),
    Rule(M.LOOK, 0.8, r"^look|notic\w+|eyes?|star(?:e|es|ed|ing)"),
    Rule(M.LOOK, 0.65, r"see|saw|seen|research|spot(?:ted)?|search\w*|screen|visible"),
    Rule(M.HEAR, 0.8, r"listen\w*|hear(?:d|ing)?|sound|loud\w*|noises?|silen(?:t|ce)"),
    Rule(M.HEAR, 0.6, r"told (?:me|us)|audio|music|speakers?|voices?|quiet\w*"),
    Rule(M.THINK, 0.75, r"imagine|wonder\w*|assum\w*|consider(?!ed)\w*|suppose|think about"),
    Rule(M.THINK, 0.6, r"think\w*|thought|guess|remember\w*|decid\w+|believe"),
    Rule(M.IDEA, 0.8, r"ideas?|reali[sz]ed?|turns out|figured? (?:it )?out|discover\w*|genius"),
    Rule(M.IDEA, 0.65, r"secret|trick|clever|smart|solution|answer|understand|learn(?:ed)?|key"),
    # Talking to the viewer
    Rule(M.GREET, 0.95, r"hello|hi|hey|welcome(?: back)?|goodbye|bye|good (?:morning|evening)"),
    Rule(M.GREET, 0.9, r"thank you|thanks|see you (?:next|soon|in|later)|subscribe"),
    Rule(M.YOU, 0.65, r"your(?:self|s)|people|viewers?|comments?|guys|let me know"),
    Rule(M.YOU, 0.45, r"you(?:'re|'ll|'ve|'d|r)?|anyone|someone|we|our"),
    Rule(M.ME, 0.7, r"honest(?:ly)?|personally|favou?rable|generous|to be fair|myself|my opinion"),
    Rule(M.ME, 0.4, r"i|i'm|i've|i'd|i'll|me|my"),
    Rule(M.CONTRAST, 0.8, r"instead|however|although|on the other hand|unlike|differen(?:t|ce)"),
    Rule(M.CONTRAST, 0.75, r"compared|rather than|versus|vs|despite|even though|alternative\w*"),
    Rule(M.CONTRAST, 0.6, r"but|others?|while|yet|except"),
    Rule(
        M.TOTAL, 0.8, r"in total|altogether|overall|adds? up|averages? out|factor in|sum(?:med)? up"
    ),
    Rule(M.TOTAL, 0.65, r"total|average|in the end|conclusion|so far|result(?:s)?"),
    Rule(M.EXPLAIN, 0.75, r"break (?:this|it|that) down|for example|example|explain\w*"),
    Rule(
        M.EXPLAIN,
        0.6,
        r"means?|reasons?|basically|because|let's say|in other words|the point|problems?",
    ),
    Rule(M.EXPLAIN, 0.55, r"how it works|works by|details?|facts?|process|discuss|called|if"),
    Rule(
        M.PRESENT, 0.65, r"here(?:'s| is| are)|this is|these are|introduc\w*|topic|show (?:you|us)"
    ),
    Rule(M.PRESENT, 0.5, r"this (?:video|one|thing|product|story|game|movie|phone|recipe)|today"),
)

# Sayings whose words must not be taken literally. They are skipped before the rules are tried.
SAYINGS = (
    r"no (?:matter|doubt|wonder|problem)|not (?:only|just)|why not|more or less|or so",
    r"kind of|sort of|you know(?: what)?|as you know|i mean|by the way|in order to",
    r"look(?:s|ed|ing)? (?:like|forward)|sounds? like|feels? like|see if",
    r"at all|after all|all right|alright|once and for all|all the (?:way|time)",
    r"at first|first time|for the first|a second|second[- ]hand|the second half",
    r"in the fall|f[ae]ll (?:in love|asleep|into)|break even|lies in|left over|on the left",
    r"tak(?:e|es|ing) (?:place|care|time|long|about|around|part)|took (?:place|about|around)",
    r"(?:take|takes|took|taking) (?=anywhere|an example|\w+ (?:minutes|hours|days|weeks|years))",
    r"anywhere(?= between| from)|make sure|let's take(?= an)|next to|every now and then",
    r"right now|the same time|had better|best friends?|keep in mind|going to|good luck",
    r"one of|this one|no one's business|pretty much|as (?:good|well|much) as|as well",
)

NEGATIONS = r"not|no|never|nothing|cannot|without|hardly|\w+n't"
# These still mean what they say after a "not"; for the rest the refusal is what gets acted out.
UNTOUCHED_BY_NEGATION = frozenset(
    (M.NO, M.RANGE, M.HALF, M.AMOUNT, M.YOU, M.ME, M.CONTRAST, M.EXPLAIN, M.UNSURE, M.GREET)
)
