import random
import threading

# Chat flavour lines for DeadLeagueBot (docket 5 batch A).
# D2: STREAMER pools with approved draft lines (8+ each)
STREAMER_WIN = [
    "{s} clip it before the ego fades",
    "{s} the patrons felt that one",
    "{s} hydrate, you earned it",
    "{s} chat has been informed of your greatness",
    "{s} certified not washed",
    "{s} the rift filed a noise complaint",
    "{s} bot.exe is impressed (rare)",
    "{s} somebody frame this",
]
STREAMER_LOSS = [
    "{s} deep breath, queue again",
    "{s} the comeback arc starts now",
    "{s} the bot believes in you, statistically",
    "{s} that game was a tutorial",
    "{s} plot armor still loading",
    "{s} we never speak of this one",
    "{s} character development in progress",
    "{s} the walk of shame to the next queue",
]
DEATHLESS = [
    "\U0001F6E1\uFE0F Zero deaths, untouchable GIGACHAD",
    "\U0001F47B Not one death, a ghost the whole game",
    "\U0001F6E1\uFE0F Deathless. The respawn timer got the day off",
    "\U0001F451 Flawless, zero deaths EZ",
]

BIG_KDA = [
    "\u2694\uFE0F Cooking every fight LETSGO",
    "\U0001F3AF Every fight went the right way 5Head",
    "\U0001F4A5 Took over the game frfr",
    "\U0001F451 That KDA belongs in a museum GIGACHAD",
]

ROUGH = [
    "\U0001F9EA Rough one, the shop ran out of potions",
    "\U0001F47B More time as a ghost than alive KEKW",
    "\U0001F3F0 The fountain saw a lot of visits. Next one o7",
    "\u2694\uFE0F Took every fight, even the ones that said no HUH",
]

WIN_DEFAULT = [
    "\U0001FA99 Another one in the bank",
    "\U0001F3F0 Base down, GG EZ",
    "\u2694\uFE0F Clean win LETSGO",
    "\U0001F48E Solid win catJAM",
]

LOSS_COMFORT = [
    "\U0001F6E1\uFE0F Can't win them all, next one is ours o7",
    "\U0001F9EA Quick potion, deep breath, queue again",
    "\U0001F52E The crystal ball says the next one is a win",
    "\U0001FA99 Every loss pays out in experience",
]

REMAKE = [
    "nobody's fault, nothing counts",
    "nothing counts, back to the queue",
    "\U0001F52E that game never happened, nothing counts",
    "free do-over, nothing counts classic",
]

WIN_STREAK = [
    "\u26A1 {n} wins in a row LETSGOOO",
    "\U0001F451 {n}-game win streak GIGACHAD",
    "\u2694\uFE0F {n} straight wins, who stops this",
    "\U0001F48E {n} in a row catJAM",
]

LOSS_STREAK = [
    "\U0001F6E1\uFE0F {n} losses in a row. Hydrate, stretch, reset o7",
    "\U0001F9EA {n} rough ones in a row, potion break?",
    "\U0001F52E {n} losses in a row, the comeback arc is loading",
]

STREAK_BROKEN = [
    "\U0001F4A5 {n}-game losing streak SNAPPED LETSGO",
    "\u26A1 {n}-loss streak over, the comeback starts here",
    "\U0001F3F0 Streak of {n} broken, back on track",
]

HELLO = [
    "Hello! o7",
    "yo yo hello there frfr",
    "greetings from the Rift side",
    "hello friend, good to see you o7",
    "hey chat, a patron appeared LETSGOOO",
    "hiya incoming like a zipline catJAM",
    "salutations, wards up for your visit",
    "hello o7 welcome to the stream",
    "what's up guardian, glad you came",
    "hello hello 5Head energy in here",
    "greetings and souls o7",
    "hey there fr, come watch the build",
    "new visitor detected, modCheck safe",
    "hello from the Nexus side o7",
    "hi friend, vibes are high today",
    "hi chat, the bot is awake",
    "Hello! Stats ready when you are 5Head",
    "o7 hello hello",
]
TIER_UP = ["\U0001F451 New tier unlocked GIGACHAD", "\u26A1 Climbed a whole tier LETSGOOO", "\U0001F3F0 New tier, new castle, same carry"]
DIVISION_UP = ["\u2694\uFE0F One division closer LETSGO", "\U0001F48E Division up catJAM", "\U0001FA99 That LP turned into a promotion EZ"]
DEMOTED = ["\U0001F6E1\uFE0F Demotion is just a run-up for the jump o7", "\U0001F52E Down a step, the climb back starts now", "\U0001F9EA Minor setback, potion and requeue"]
MASTER_PROMO = ["\U0001F451 Welcome to lowmastas GIGACHAD LETSGOOO", "\u26A1 Welcome to lowmastas chat, we made it CAUGHT EZ"]
GRANDMASTER_PROMO = ["\U0001F451 Welcome to the big leagues, Grandmaster. Challenger is so close we can smell it chat GIGACHAD", "\U0001F3F0 Grandmaster unlocked. Challenger is so close we can smell it chat LETSGOOO 5Head"]
CHALLENGER_PROMO = ["\U0001F451\U0001F451 We did it! Now for the real final boss... Rank 1. GIGACHAD LETSGOOO", "\U0001F4A5 CHALLENGER. We did it! Now for the real final boss... Rank 1. lebronJAM EZ"]
PENTAKILL = ["\U0001F4A5\U0001F4A5 PENTAKILL \u26A1 five down, the Rift goes quiet GIGACHAD LETSGOOO", "\U0001F4A5\U0001F4A5 PENTAKILL \U0001F451 chat just witnessed history CAUGHT EZ", "\U0001F4A5\U0001F4A5 PENTAKILL \u2694\uFE0F all five sent to the fountain KEKW LETSGOOO"]
PERFECT = ["\U0001F4A5\U0001F4A5 PERFECT GAME \U0001F6E1\uFE0F won without a scratch GIGACHAD EZ", "\U0001F4A5\U0001F4A5 PERFECT GAME \U0001F451 zero deaths, Nexus down, frame it 5Head LETSGO", "\U0001F4A5\U0001F4A5 PERFECT GAME \U0001F47B the enemy never even found us modCheck EZ"]
RARE_EGG = ["\U0001F48E RARE \U0001F48E \U0001FA99 the patrons dropped a bonus soul for chat catJAM LETSGO", "\U0001F48E RARE \U0001F48E \U0001F52E the crystal ball saw this coming 5Head frfr", "\U0001F48E RARE \U0001F48E \U0001F3F0 even the guardians stopped to clap GIGACHAD o7", "\U0001F48E RARE \U0001F48E \u26A1 zipline straight to the next game lebronJAM LETSGOOO", "\U0001F48E RARE \U0001F48E \U0001F47B Baron whispers GG from the pit HUHH KEKW", "\U0001F48E RARE \U0001F48E \U0001F3AF 1 in 50 line unlocked, screenshot it CAUGHT NERD"]
KDA_HIGH = ["\U0001F451 museum KDA"]
KDA_LOW = ["\U0001F9EA the deaths were for science"]
CS_HIGH = ["\U0001FA99 farming simulator champion"]
CS_LOW = ["the minions say thanks for sparing them"]
VISION_HIGH = ["\U0001F52E sees everything"]
VISION_LOW = ["\U0001F47B wards are free btw"]
KP_HIGH = ["\u2694\uFE0F in every fight"]
KP_LOW = ["the fights were elsewhere HUH"]
DAMAGE_HIGH = ["\U0001F4A5 damage chart topper"]
DAMAGE_LOW = ["\U0001F6E1\uFE0F peaceful game"]
# Batch E chat commands (seed lines; bigger pools come from the line-drafting job, Owner approves)
LURK = [
    "Ty for the lurk, love u fr <3",
    "thanks for lurking o7 souls saved",
    "lurk appreciated, catch you later KEKW",
    "ty for watching quietly, modCheck ok",
    "lurking like a champ, ty o7",
    "quiet mode unlocked LETSGOOO",
    "thanks for the lurk, see soon fr",
    "lurker spotted catJAM, ty love u",
    "off to lurk, chat will miss you o7",
    "ty for keeping the stream on <3",
    "lurking 5Head style, thank you",
    "lurk mode on, we'll keep the seat warm o7",
    "thanks for lurking, wards still up o7",
    "safe lurking, come back soon fr",
    "lurk noted guardian, ty o7",
]
UNLURK = [
    "Welcome back from the lurk o7",
    "back from the lurk LETSGOOO",
    "a lurker surfaces like a zipline KEKW",
    "welcome back 5Head friend",
    "hi again, glad you're up and about",
    "the lurker returns, welcome back o7",
    "back in the lobby catJAM",
    "welcome to the front row fr",
    "good to see you active again",
    "lurk over, you're on the roster now",
    "reappeared in chat 5Head o7",
    "the patron returns LETSGOOO",
    "welcome back, souls secured for you",
    "yooo out of lurk mode at last",
    "back from the shadows fr, welcome",
]
HI = [
    "hi hi o7",
    "HI chat frfr",
    "hiya, good to see you catJAM",
    "hey you there 5Head",
    "hi friend, glad you dropped by",
    "hola from the Deadlock side",
    "hi o7 come say it with me",
    "heyy LETSGOOO you made it",
    "hi chat, wards are up",
    "yo, saying hi o7",
    "HI and welcome catJAM",
    "heyoo fr, souls on the line",
    "hi from Baron lane o7",
    "hiii guardians gathering in",
    "hi hi, nice to see you",
]
GM = [
    "gm chat o7",
    "good morning guardians frfr",
    "gm gm, Baron is up early KEKW",
    "rise and shine minions LETSGOOO",
    "morning souls incoming catJAM",
    "GM from the Rift side",
    "gm friends, first ward of the day",
    "good morning o7 coffee time fr",
    "GM chat 5Head energy rising",
    "hello sunshine, ziplines loading",
    "mornings are for minions GM o7",
    "rise up patrons, it's GM fr",
    "gm everyone modCheck passed",
    "gm, the Rift saved you a seat o7",
    "the Rift awakens, gm chat",
]
GN = [
    "gn, sleep well o7",
    "goodnight friends, dreams of souls KEKW",
    "off to bed like a lurker guardian catJAM",
    "see you next stream, rest up fr <3",
    "gn chat, wards placed for tomorrow",
    "gn chat, the Nexus can wait till tomorrow <3",
    "gn everyone, Baron dreams await o7",
    "closing shop, rest well frfr",
    "goodnight guardians sleep tight",
    "time to rest, see you at next stream",
    "zipping off to bed now gn o7",
    "rest your hands tonight, see you soon",
    "rest easy patrons, gn o7",
    "the stream sleeps but minions don't gn",
    "sweet dreams chat o7 see you next time",
]

DL_WIN = [
    "🪙 Patrons paid up, souls collected Clap",
    "🏰 Guardian down, shrine is ours",
    "⚔️ Mid boss melted LETSGO",
    "💎 Urn secured clean and tidy",
    "🛡️ Zipline out, win secured catJAM",
    "⚡ Soul Urn snap GG LETSGOOO",
    "👻 Walkers swept, no leftovers 5Head",
    "🎯 Shrine held, patrons proud Clap",
    "🔥 Mid boss gone in one go",
    "🏰 Guardian core popped KEKW",
    "⚔️ Urn run flawless GIGACHAD",
    "🔮 Walkers deleted, patrons clap",
]

DL_LOSS = [
    "🪙 Lost a few souls, we rebuild o7",
    "⚔️ Mid boss won this one KEKW",
    "💎 Urn slipped, queue again o7",
    "🛡️ Guardian tried, walker got us",
    "🧪 Rejuvenator was late, my bad o7",
    "🔮 Patron is silent, next game we speak",
    "👻 Walkers ghosted the push KEKW",
    "🌀 Zipline missed, oh well o7",
    "⚡ Soul Urn denied, rematch soon",
    "🎯 Shrine miss, we practice 5Head",
    "🏰 Guardian died fighting, respect o7",
    "🛡️ Patrons forgive, queue up again o7",
]

POOLS = {"STREAMER_WIN": STREAMER_WIN, "STREAMER_LOSS": STREAMER_LOSS, "DEATHLESS": DEATHLESS, "BIG_KDA": BIG_KDA, "ROUGH": ROUGH, "WIN_DEFAULT": WIN_DEFAULT, "LOSS_COMFORT": LOSS_COMFORT, "REMAKE": REMAKE, "WIN_STREAK": WIN_STREAK, "LOSS_STREAK": LOSS_STREAK, "STREAK_BROKEN": STREAK_BROKEN,
                "HELLO": HELLO, "TIER_UP": TIER_UP, "DIVISION_UP": DIVISION_UP, "DEMOTED": DEMOTED, "MASTER_PROMO": MASTER_PROMO, "GRANDMASTER_PROMO": GRANDMASTER_PROMO, "CHALLENGER_PROMO": CHALLENGER_PROMO, "PENTAKILL": PENTAKILL, "PERFECT": PERFECT,
                "RARE_EGG": RARE_EGG, "KDA_HIGH": KDA_HIGH, "KDA_LOW": KDA_LOW, "CS_HIGH": CS_HIGH, "CS_LOW": CS_LOW, "VISION_HIGH": VISION_HIGH, "VISION_LOW": VISION_LOW, "KP_HIGH": KP_HIGH, "KP_LOW": KP_LOW, "DAMAGE_HIGH": DAMAGE_HIGH, "DAMAGE_LOW": DAMAGE_LOW,
         "LURK": LURK, "UNLURK": UNLURK, "HI": HI, "GM": GM, "GN": GN,
         "DL_WIN": DL_WIN, "DL_LOSS": DL_LOSS}

RARE_ODDS = 50


class LinePicker:
    def __init__(self, choose=None, rare=None):
        self.choose = choose or random.choice
        if rare is None:
            rare = never_rare if choose else roll_rare
        self.rare = rare
        self.last_line = {}
        self.recent = {}
        self.lock = threading.Lock()

    def pick(self, name, pool):
        # NO-REPEAT WINDOW (Owner 12/7): window = len(pool) // 2 (so a 2- or 3-line pool still only blocks the last line).
        # self.recent[name] = list of the lines picked for this name, newest LAST; keep only the last `window` of them.
        # candidates = [line for line in pool if line not in self.recent[name]]; if candidates is empty use list(pool).
        # line = self.choose(candidates); append line to self.recent[name] and trim it to the last `window` items
        # (window 0, a 1-line pool: keep the list empty); also set self.last_line[name] = line.
        # Do all of it inside `with self.lock:` and return line.
        window = len(pool) // 2
        with self.lock:
            recent = self.recent.setdefault(name, [])
            candidates = [line for line in pool if line not in recent]
            if not candidates:
                candidates = list(pool)
            line = self.choose(candidates)
            recent.append(line)
            trimmed = recent[-window:] if window else []
            self.recent[name] = trimmed
            self.last_line[name] = line
        return line


def reaction_pool(summary):
    k, d, a = summary["kills"], summary["deaths"], summary["assists"]
    win = summary["win"]
    if d == 0 and k + a >= 3:
        return "DEATHLESS"
    if d >= 1 and k + a >= 5 * d:
        return "BIG_KDA"
    if d >= 10:
        return "ROUGH"
    if win is True:
        return "WIN_DEFAULT"
    return "LOSS_COMFORT"


def streak_after(streak, result):
    if result == "win":
        return streak + 1 if streak > 0 else 1
    if result == "loss":
        return streak - 1 if streak < 0 else -1
    return streak


def streak_pool(old, new):
    if new >= 3:
        return ("WIN_STREAK", new)
    if new <= -3:
        return ("LOSS_STREAK", -new)
    if old <= -3 and new == 1:
        return ("STREAK_BROKEN", -old)


def egg_pool(summary):
    if summary.get("penta_kills", 0) >= 1:
        return "PENTAKILL"
    k, d, a = summary["kills"], summary["deaths"], summary["assists"]
    if summary["win"] is True and d == 0 and k + a >= 10:
        return "PERFECT"
    return None


STAT_LIMITS = {"cs": ("cs_per_min", 8, 5), "vision": ("vision_score", 40, 15), "kp": ("kill_participation", 70, 35), "damage": ("damage", 30000, 10000)}


def stat_tail_pool(summary, name):
    if summary.get("remake"):
        return None
    mode = summary.get("mode", "league")
    if mode != "league" and name in ("cs", "vision"):
        return None
    if mode == "arena" and name == "kp":
        return None
    if name == "kda":
        k, d, a = summary["kills"], summary["deaths"], summary["assists"]
        if d == 0:
            return "KDA_HIGH" if k + a >= 1 else None
        ratio = (k + a) / d
        if ratio >= 5:
            return "KDA_HIGH"
        if ratio < 1:
            return "KDA_LOW"
        return None
    if name not in STAT_LIMITS:
        return None
    key, high, low = STAT_LIMITS[name]
    value = summary[key]
    if value >= high:
        return name.upper() + "_HIGH"
    if value < low:
        return name.upper() + "_LOW"
    return None


def roll_rare():
    return random.randint(1, RARE_ODDS) == 1


def never_rare():
    return False
