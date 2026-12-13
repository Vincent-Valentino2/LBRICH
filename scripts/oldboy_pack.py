"""Builds the two Oldboy (2003) cinematic story packs in docs/stories/.

  oldboy.story.json        the full story, ending included (Oh Dae-su's side)
  oldboy-half.story.json   first half only, no spoilers: stops when the five-day game begins

Narration is original writing: no dialogue from the film is quoted or translated. Characters are drawn from
the text designs only, never from the actors. Violence is implied, never shown.

Run: python3 scripts/oldboy_pack.py
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "docs" / "stories"


def vid(frame, keyframe, motion, cue=None, fx=None, sfx=None, dur=6):
    return {"kind": "video", "frame": frame, "keyframe": keyframe, "motion": motion, "cue": cue, "fx": fx, "sfx": sfx, "dur": dur}


def still(frame, keyframe, move="push-in slow", cue=None, fx=None, sfx=None, dur=6):
    return {"kind": "still", "frame": frame, "keyframe": keyframe, "move": move, "cue": cue, "fx": fx, "sfx": sfx, "dur": dur}


def title(text, cue=None, sfx=None, dur=4):
    return {"kind": "title", "text": text, "cue": cue, "sfx": sfx, "dur": dur}


def black(dur=2, sfx=None, cue=None):
    return {"kind": "black", "dur": dur, "sfx": sfx, "cue": cue}


def scene(n, act, name, location, lines, shots):
    sid = f"s{n:02d}"
    out_lines = []
    for ln in lines:
        if isinstance(ln, tuple):
            out_lines.append({"say": ln[0], "hold_after": ln[1]})
        else:
            out_lines.append({"say": ln})
    out_shots = []
    for i, sh in enumerate(shots, 1):
        out_shots.append({"id": f"{sid}-{i:02d}", **{k: v for k, v in sh.items() if v is not None}})
    return {"id": sid, "act": act, "name": name, "location": location, "lines": out_lines, "shots": out_shots}


CAST = [
    {"id": "daesu", "ref": "REF-DAESU", "name": "Oh Dae-su", "role": "point of view, after fifteen years in the room",
     "design": "Korean man in his late 40s, wild thick black hair to the collar with grey streaks, heavy brows, gaunt cheeks, "
               "intense dark eyes, faint scar on the chin, cheap ill-fitting dark grey suit with an open-collar white shirt. "
               "Broad shoulders, hard knuckles, stands slightly hunched like a boxer."},
    {"id": "daesu88", "ref": "REF-DAESU88", "name": "Young Dae-su", "role": "the same man in 1988, before the room",
     "design": "Korean man in his early 30s, round soft face, neat side-parted short black hair, flushed cheeks, loosened "
               "patterned tie, wrinkled beige office shirt and brown suit trousers, cheap wristwatch. Loud, sloppy, harmless."},
    {"id": "mido", "ref": "REF-MIDO", "name": "Mi-do", "role": "young sushi chef who decides to help him",
     "design": "Korean woman of about 20, small and slight, chin-length black bob with a straight fringe, large curious eyes, "
               "no makeup, white chef's jacket at work, oversized grey hoodie at home. Quick, direct, unafraid."},
    {"id": "woojin", "ref": "REF-WOOJIN", "name": "Lee Woo-jin", "role": "the man who paid for the room",
     "design": "Korean man who looks about 35, slim and very still, smooth pale face, short neat black hair swept back, thin "
               "elegant eyebrows, faint polite smile, perfectly tailored charcoal suit and camel overcoat, black leather gloves."},
    {"id": "joohwan", "ref": "REF-JOOHWAN", "name": "Joo-hwan", "role": "Dae-su's oldest friend",
     "design": "Korean man in his early 30s in 1988, tall and thin, square glasses, short neat hair, navy windbreaker over a "
               "sweater, a patient, tired expression."},
    {"id": "park", "ref": "REF-PARK", "name": "Park", "role": "runs the private prison",
     "design": "Stocky Korean man in his 50s, slicked-back thinning hair, gold-rimmed tinted glasses, shiny maroon shirt open "
               "at the neck, gold chain, cigarette in hand, the smug face of a small businessman."},
    {"id": "suah", "ref": "REF-SUAH", "name": "Soo-ah", "role": "Woo-jin's sister, seen only in the past",
     "design": "Korean schoolgirl of about 17 in the 1970s, long straight black hair held back with a white band, navy "
               "sailor-collar school uniform, gentle smile, slightly sad eyes."},
]

LOCATIONS = [
    {"id": "black", "ambience": None},
    {"id": "police", "desc": "1988 Seoul police station at night, scuffed green walls, metal desks, fluorescent tubes", "ambience": "office-hum"},
    {"id": "street", "desc": "1988 Seoul back street at night in heavy rain, one lit phone booth, wet asphalt", "ambience": "rain-window"},
    {"id": "room", "desc": "windowless cell made up like a cheap hotel room: flowered wallpaper, bed, desk, TV, a painting, a steel door with a slot", "ambience": "fridge-hum"},
    {"id": "rooftop", "desc": "gravel rooftop of an office building at dusk, water tanks, the city all around", "ambience": "drip-wind"},
    {"id": "sushi", "desc": "small late-night sushi bar, wooden counter, glass case of fish, warm low light", "ambience": "diner-murmur"},
    {"id": "apartment", "desc": "Mi-do's tiny one-room apartment, floor mattress, kitchenette, a lamp, plants on the sill", "ambience": "fridge-hum"},
    {"id": "city", "desc": "2003 Seoul streets, back alleys and food stalls at night, neon and delivery scooters", "ambience": "diner-murmur"},
    {"id": "prison", "desc": "the hidden 7.5th floor: a shabby office and a long narrow green corridor lit by fluorescent tubes", "ambience": "footsteps-corridor"},
    {"id": "school", "desc": "an old high school in the afternoon: empty corridors, classrooms, a dusty library of yearbooks", "ambience": "clock-room"},
    {"id": "dam", "desc": "a high concrete dam over a grey river at dusk, a railing, wind", "ambience": "waves-far"},
    {"id": "penthouse", "desc": "a minimal glass penthouse at the top of a tower at night, marble floor, the city below, a private elevator", "ambience": "room-tone-low"},
    {"id": "snow", "desc": "a wide empty field of snow under a white sky, one bare tree", "ambience": "drip-wind"},
]

SCENES = [
    scene(1, 0, "Cold open", "black", [
        ("For fifteen years, I ate the same meal.", 1.2),
        "Fried dumplings. Pushed through a slot at the bottom of a steel door, every day.",
        ("I never saw who made them. I never found out why I was there.", 1.0),
        ("When they finally let me out, I thought the question was why they locked me up.", 1.0),
        ("It wasn't. The question was why they let me go.", 2.0),
    ], [
        black(3, ["lid-close"]),
        still("extreme close-up, low", "a dented metal tray of fried dumplings sliding through a narrow slot at the bottom of a steel door, harsh light from outside", "push-in slow", "dumplings", ["flicker"]),
        vid("wide, static, from behind", "REF-DAESU seen from behind, sitting on the edge of a bed in a windowless room, lit only by the blue glow of a television", "the TV light flickers across the wall; he does not move", "never", ["flicker"], ["drone-low"], 7),
        still("close-up, centred", "REF-DAESU's face in deep shadow, wild hair, eyes fixed straight ahead, a single line of light across his eyes", "push-in slow", "thought", None, None, 6),
        title("OLDBOY (2003)\nOh Dae-su's story", "go", ["stinger-hit"]),
    ]),
    scene(2, 1, "The worst birthday", "police", [
        "Seoul, 1988. Oh Dae-su sells things for a living. He has a wife, a little daughter, and a drinking problem.",
        "Tonight is his daughter's birthday. Her present is under his arm: a pair of white paper angel wings in a box with a ribbon.",
        ("He never gets it home. He spends the night in a police station instead, too drunk to stand, making a scene for anyone who'll watch.", 1.0),
        ("Around midnight, his oldest friend, Joo-hwan, comes to take him home.", 1.0),
    ], [
        vid("wide, static", "a cramped 1988 Seoul police station at night, scuffed green walls, metal desks, two tired officers, a drunk man in a brown suit slumped on a bench at the back", "a fluorescent tube flickers; an officer turns a page", None, ["flicker"], None, 7),
        still("insert, detail", "a small white gift box tied with a red ribbon on a police station bench, a pair of folded white paper angel wings peeking out", "push-in slow", "wings", ["dust"]),
        still("medium, eye level", "REF-DAESU88 laughing loudly with his tie undone, sitting in front of a police desk, an annoyed officer glaring at him", "drift right", "scene"),
        still("wide, doorway", "REF-JOOHWAN in a navy windbreaker standing in the police station doorway, bowing apologetically to an officer, rain on his shoulders", "none", "Joo-hwan"),
    ]),
    scene(3, 1, "The phone booth", "street", [
        "Outside it's pouring. Dae-su stumbles into a phone booth to call his little girl and say happy birthday.",
        "He passes the receiver to Joo-hwan for a moment, so his friend can say it too.",
        ("When Joo-hwan turns back, the booth is empty.", 1.5),
        ("The paper wings lie on the wet pavement. Dae-su is gone.", 2.0),
    ], [
        vid("wide, high angle", "a 1988 Seoul back street at night in heavy rain, a single lit phone booth, two men crowded inside it", "rain streams down; the booth light hums", None, ["rain-shadow"], ["rain-window"], 7),
        still("medium, through glass", "REF-JOOHWAN holding a phone receiver, turning to look behind him, the phone booth door swinging open onto the empty rainy street", "push-in slow", "empty", None, ["phone-ring-far"]),
        still("insert, top-down", "a soaked white gift box and crushed paper angel wings lying in a puddle on dark asphalt, rain hitting the water", "push-in slow", "wings"),
        black(3, ["drone-rise"], "gone"),
    ]),
    scene(4, 1, "The room", "room", [
        "He wakes up in a room.",
        "A bed. A desk. A television. A painting on the wall. Flowered wallpaper. No window. A steel door with a slot at the bottom.",
        ("He asks the door why. He asks it a thousand times. The door never answers. Only the dumplings come.", 1.0),
        ("And every night, at the same hour, gas hisses from a vent in the ceiling, and he sleeps.", 1.5),
    ], [
        still("wide, static", "a windowless room made up like a cheap hotel room, faded flowered wallpaper, a single bed, a desk, an old television, a framed painting, a steel door; REF-DAESU88 sitting up in the bed, confused", "none", "room", None, None, 7),
        still("close-up, low angle", "REF-DAESU88 pounding both fists against a steel door, mouth open, face red", "push-in slow", "thousand", None, ["punch-muffled"]),
        still("insert, detail", "a dented metal tray of fried dumplings and a cup of water left on the floor in front of a slot in a steel door", "none", "dumplings"),
        vid("close-up, looking up", "a small metal vent in a yellowed ceiling, a thin pale mist starting to drift out of it", "a faint mist slowly curls down out of the vent", "gas", ["smoke"], ["drone-low"]),
    ]),
    scene(5, 1, "The news", "room", [
        "A year in, the television tells him his wife has been murdered.",
        "The police have a suspect. His fingerprints are all over the scene. The suspect is Oh Dae-su.",
        "His daughter has been sent overseas, to be adopted by strangers.",
        ("To everyone outside, he's a killer on the run. And he can't even prove he's still alive.", 1.5),
    ], [
        vid("medium, static", "an old television in a dark room showing a news broadcast, its blue light on the flowered wallpaper", "the screen light flickers and shifts", None, ["flicker"]),
        still("close-up", "REF-DAESU88's face lit blue by a television, completely frozen, tears on his cheeks", "push-in slow", "suspect"),
        still("insert, screen", "a blurry photograph of a small smiling girl on an old television screen, scan lines across it", "push-in slow", "daughter", ["oldfilm"]),
        still("wide, high angle", "REF-DAESU88 curled on the floor of the windowless room, small in the frame, the TV glow on him", "none", "alive", None, ["drone-low"], 7),
    ]),
    scene(6, 2, "Fifteen years", "room", [
        "So he makes a plan.",
        "He writes down every person he ever wronged. Notebook after notebook of names. Somewhere in that list is the reason.",
        "He hits the wall until his knuckles turn to stone. He boxes with the television until he's faster than the people on it.",
        "Every night, with a pair of steel chopsticks, he scrapes at the wall behind his bed.",
        ("And every year, he marks his hand with ink. One line. Then another. Then fifteen.", 2.0),
    ], [
        still("insert, top-down", "a stack of cheap notebooks on a desk, every page covered edge to edge in handwritten names", "push-in slow", "names"),
        vid("medium, eye level", "REF-DAESU, older now with wild hair, shadow-boxing in front of a television in the windowless room, sweat on his face", "he throws fast punches at the air; the TV light flickers", "boxes", ["flicker"], ["punch-muffled"], 7),
        still("extreme close-up", "a pair of steel chopsticks scraping a small dark hole in crumbling plaster behind a bed, plaster dust falling", "push-in slow", "chopsticks", ["dust"]),
        still("insert, detail", "the back of a man's hand resting on a desk, fifteen small crude ink tally lines across it", "push-in slow", "fifteen", None, ["stinger-hit"]),
    ]),
    scene(7, 2, "Out", "rooftop", [
        ("In the fifteenth year, the hole reaches the outside. He pushes a finger through and feels rain.", 1.2),
        "That same night, the gas comes early.",
        "He wakes up on a rooftop in the middle of the city, climbing out of an open trunk, wearing a new suit.",
        ("He's free. He has no idea why.", 2.0),
    ], [
        still("extreme close-up", "a fingertip pushed through a small rough hole in a wall, raindrops landing on it, a sliver of night outside", "push-in slow", "rain", ["rain-shadow"], ["rain-window"]),
        vid("wide, static", "a gravel rooftop at dusk, water tanks, the city all around, an open old-fashioned travel trunk; REF-DAESU climbing out of it in a cheap new suit", "wind moves his hair as he slowly stands", "rooftop", None, ["drip-wind"], 7),
        still("medium, from behind", "REF-DAESU standing at the edge of a rooftop at dusk, looking out over a huge modern city he doesn't recognise", "push-out slow", "free", None, None, 7),
    ]),
    scene(8, 2, "The sushi bar", "sushi", [
        "He walks until he finds a sushi bar. He tells the young chef behind the counter that he wants to eat something alive.",
        "Her name is Mi-do. She serves it to him and watches him eat it. Then she watches him slide off the stool and hit the floor.",
        ("He wakes up in her apartment. She's read the notebooks in his pocket. She isn't scared of him. She wants to know how the story ends.", 1.5),
    ], [
        still("wide, eye level", "a small late-night sushi bar with a wooden counter, warm low light, REF-MIDO in a white chef's jacket behind the counter, REF-DAESU alone on a stool", "drift left", None, None, ["cutlery"], 7),
        still("close-up", "REF-MIDO leaning on the sushi counter, watching someone off-screen with wide curious eyes", "push-in slow", "Mi-do"),
        still("wide, low angle", "REF-DAESU lying on the floor beside an overturned bar stool, REF-MIDO leaning over the counter to look down at him", "none", "floor", None, ["chair-scrape"]),
        still("medium, lamp light", "a tiny apartment at night, REF-DAESU asleep on a floor mattress, REF-MIDO in a grey hoodie sitting cross-legged nearby reading a battered notebook", "push-in slow", "notebooks"),
    ]),
    scene(9, 2, "The voice", "apartment", [
        "In the pocket of the new suit there's a wallet full of cash, and a phone.",
        "It rings. A calm, educated voice. The man knows about the room. He knows about the dumplings. He sounds like he's enjoying himself.",
        ("Dae-su has one clue in the whole world, and it's his sense of taste.", 1.5),
    ], [
        still("insert, top-down", "a fat leather wallet stuffed with banknotes and a silver flip phone on a small kitchen table", "push-in slow"),
        vid("close-up", "a silver flip phone on a kitchen table, its screen glowing in the dark", "the phone buzzes and the screen light pulses", "rings", None, ["phone-ring-far"]),
        still("close-up, side", "REF-DAESU holding a flip phone to his ear in a dark kitchen, jaw clenched, eyes wide", "push-in slow", "enjoying", None, ["drone-low"]),
    ]),
    scene(10, 2, "The taste", "city", [
        "Fifteen years of the same dumplings. He'd know them anywhere.",
        "With Mi-do beside him, he eats his way across the city, one takeaway place after another, until a single bite stops him cold.",
        ("He follows the delivery driver to an ordinary building. Between the seventh floor and the eighth, there's a floor that isn't on any sign.", 1.5),
    ], [
        still("insert, top-down", "dozens of open takeaway boxes of fried dumplings covering a small table, chopsticks everywhere", "drift right", "anywhere"),
        still("close-up", "REF-DAESU chewing slowly with his eyes shut, REF-MIDO watching him across a cluttered table", "push-in slow", "bite", None, ["stinger-hit"]),
        vid("wide, static", "a narrow Seoul alley at night with neon signs, a delivery scooter pulling away, REF-DAESU following on foot at a distance", "a passing car's headlights sweep across the walls", "follows", ["sweep"], None, 7),
        still("low angle", "a dim concrete stairwell, a painted 7 on one wall and an 8 above it, and between them an unmarked grey steel door", "push-in slow", "sign", ["flicker"], ["drone-rise"]),
    ]),
    scene(11, 3, "The 7.5th floor", "prison", [
        "It's a business. People pay to make other people disappear for a while. No questions asked.",
        "The man who runs it, Park, won't say who paid. Dae-su helps him change his mind, with a claw hammer and a great deal of patience.",
        "Park hands over a cassette: the client's voice. Then Dae-su steps into the corridor, and the corridor is full of Park's men.",
        ("There's one way out, and it goes through every one of them.", 1.5),
    ], [
        still("wide, static", "a shabby office with wood panelling and a cheap desk, REF-PARK sitting behind it with a cigarette, sweating", "push-in slow", "business", ["smoke"]),
        still("insert, detail", "a claw hammer resting on a cluttered office desk next to an overflowing ashtray", "push-in slow", "hammer", None, ["knife-lift"]),
        still("insert, detail", "an unlabelled cassette tape held between two fingers", "none", "cassette"),
        vid("wide, symmetrical, long lens", "a long narrow corridor lit by green fluorescent tubes, a crowd of men with pipes and bats at the far end, REF-DAESU a dark silhouette in the foreground holding a hammer", "the tubes flicker; the men shift their weight", "corridor", ["flicker"], ["footsteps-corridor", "punch-muffled"], 8),
        still("wide, static", "the same green corridor afterwards, blurry shapes of men on the floor, REF-DAESU leaning against the wall at the far end, breathing hard", "push-in slow", "every", None, ["tinnitus"], 7),
    ]),
    scene(12, 3, "The man in the coat", "city", [
        "He makes it to the street and collapses. A stranger in a good coat helps him into a taxi and tells the driver where to take him.",
        "Later, Dae-su realises the stranger knew exactly where Mi-do lived.",
        ("The stranger is the voice. His name is Lee Woo-jin. Rich, young-looking, and perfectly calm.", 1.0),
        "He proposes a game. Five days. If Dae-su can find out why he was locked away, Woo-jin will kill himself. If he can't, Mi-do will die.",
        ("Dae-su could kill him right there. Woo-jin knows he won't. Not before he knows why.", 1.5),
    ], [
        still("wide, night", "a man in a camel overcoat helping a bloodied REF-DAESU into the back of a taxi on a neon-lit street", "none", "taxi", None, ["rain-window"]),
        still("medium, street lamp", "REF-WOOJIN standing alone under a street lamp in a camel overcoat and black gloves, hands folded, a faint polite smile", "push-in slow", "Woo-jin", None, ["drone-low"]),
        still("two-shot, wide gap", "REF-DAESU and REF-WOOJIN facing each other across an empty street at night, far apart", "none", "game", None, None, 7),
        title("FIVE DAYS", "Five", ["stinger-hit"], 3),
    ]),
    scene(13, 3, "Mi-do", "apartment", [
        "Mi-do doesn't leave. She knows what he is: a man with fifteen years missing and blood on his sleeves. She stays anyway.",
        "In the tiny apartment, the two of them fall for each other, fast and strangely, as if it had been decided somewhere else.",
        ("For the first time since 1988, Dae-su isn't alone.", 1.5),
    ], [
        still("medium, warm lamp", "REF-MIDO bandaging REF-DAESU's bruised hand at a small kitchen table under a warm lamp", "push-in slow", "stays"),
        still("wide, silhouette", "two silhouettes sitting close together at a small apartment window at night, city lights beyond", "none", "fall", ["dust"]),
        still("insert, detail", "a young woman's hand resting on the back of a man's hand that has fifteen faded ink lines across it", "push-in slow", "alone"),
    ]),
    scene(14, 4, "The old school", "school", [
        "The answer is in his past, so he goes back to it. His old high school.",
        "Old yearbooks. Woo-jin was there, a year behind him. And so was Woo-jin's sister, Soo-ah.",
        ("Dae-su remembers her. Then he remembers more.", 2.0),
    ], [
        vid("wide, static", "an empty old school corridor in the late afternoon, sunlight through tall windows, dust in the air", "dust motes drift slowly through the light", "school", ["dust"], ["clock-room"], 7),
        still("insert, top-down", "an old school yearbook open on a library table, rows of small black-and-white student photos", "push-in slow", "yearbooks"),
        still("insert, photograph", "a faded black-and-white yearbook photo of REF-SUAH in a sailor-collar school uniform, smiling", "push-in slow", "Soo-ah", ["oldfilm"]),
        still("close-up", "REF-DAESU at a library table, his hand frozen on a yearbook page, his face going pale", "push-in slow", "more", None, ["drone-rise"]),
    ]),
    scene(15, 4, "What he saw", "school", [
        "Long before the room, a schoolboy took a shortcut through an empty classroom and saw something through a window: Woo-jin and his sister, far closer than a brother and sister should be.",
        ("He didn't mean anything by it. He told one friend. Joo-hwan.", 1.0),
        "Then he changed schools and forgot all about it. The rumour didn't forget. It grew, the way rumours do, until Soo-ah couldn't bear it.",
        ("She went to the dam. Her brother went with her. He held her hand, and then he let it go.", 2.5),
    ], [
        still("medium, from behind", "a teenage boy in a 1970s school uniform seen from behind, looking through a dusty classroom window into the room beyond", "push-in slow", "window", ["oldfilm", "dust"]),
        still("insert, frosted glass", "two blurred shapes behind frosted glass, impossible to make out, warm afternoon light", "none", "closer", ["oldfilm"]),
        still("medium, two-shot", "two schoolboys in 1970s uniforms whispering beside a row of bicycles, one of them laughing", "drift left", "friend", ["oldfilm"]),
        vid("wide, static, far", "a high concrete dam at dusk over a grey river, two tiny figures standing at the railing, a girl's long hair and skirt moving in the wind", "the wind moves her hair; the water churns far below", "dam", ["oldfilm"], ["waves-far"], 7),
        black(3, None, "go"),
    ]),
    scene(16, 5, "The penthouse", "penthouse", [
        "Dae-su goes up Woo-jin's tower with the answer. He thinks he's won.",
        ("Woo-jin listens politely. Then he corrects him. The real question was never why he locked Dae-su up. It was why he let him out.", 1.5),
        ("He slides a purple box across the table. Inside is a photo album. It begins with a little girl and a pair of white paper wings.", 1.2),
        ("It ends with Mi-do.", 3.0),
    ], [
        still("wide, static", "a minimal glass penthouse at night with a marble floor and the city glittering far below, REF-WOOJIN seated at a long glass table, REF-DAESU standing far from him", "push-in slow", "tower", None, None, 7),
        still("close-up", "REF-WOOJIN's calm face in cold light, a faint smile", "push-in slow", "corrects"),
        still("insert, detail", "a square purple gift box on a glass table, a black-gloved hand pushing it forward", "push-in slow", "purple"),
        still("insert, top-down", "an open photo album, a faded photo of a little girl wearing white paper angel wings at a birthday table", "push-in slow", "wings", ["oldfilm"]),
        still("insert, top-down", "a photo album page with a recent snapshot of REF-MIDO in a white chef's jacket behind a sushi counter", "push-in slow", "Mi-do", None, ["stinger-hit", "tinnitus"], 7),
    ]),
    scene(17, 5, "The price", "penthouse", [
        "None of it was chance. The sushi bar. The phone call. The pull between them. A hypnotist planted it, in both of them, while they slept.",
        "Woo-jin's revenge was never the room. It was this moment.",
        "Dae-su gets down on the marble and begs. He'll be a dog. He'll be anything, if Mi-do never finds out.",
        ("And to prove he'll never tell, he silences himself, in the one way that can't be undone.", 2.5),
    ], [
        still("insert, dim", "an old wooden metronome ticking on a small table in a dim room, a woman's hand resting beside it", "push-in slow", "hypnotist", ["oldfilm"], ["clock-room"]),
        still("wide, high angle", "REF-DAESU on his knees on a vast marble floor, very small in the frame, REF-WOOJIN standing over him", "none", "begs", None, None, 7),
        still("close-up, low angle", "REF-WOOJIN looking down, his face unreadable, city lights behind him", "push-in slow", "anything"),
        black(4, ["knife-lift"], "silences"),
    ]),
    scene(18, 5, "The elevator", "penthouse", [
        "Woo-jin has nothing left. His sister is gone. His revenge is finished.",
        ("He steps into his private elevator, the doors slide shut, and his story ends there.", 3.0),
    ], [
        vid("medium, symmetrical", "REF-WOOJIN standing perfectly still inside a golden-lit private elevator, facing out, the doors beginning to close", "the elevator doors slowly slide shut on him", "elevator", None, ["room-tone-low"], 7),
        black(4, ["gunshot-room"], "ends"),
    ]),
    scene(19, 6, "Snow", "snow", [
        "Months later, in a field of snow, Dae-su finds the hypnotist again. He asks her to take the secret away, and leave only the man who loves Mi-do.",
        ("She does what she can. When he opens his eyes, Mi-do is there, holding him.", 1.2),
        ("He smiles. Or almost. Nobody, not even Dae-su, can say which half of him came back.", 2.0),
        ("I spent fifteen years asking why. I never asked what I'd do with the answer.", 3.0),
    ], [
        still("wide, static", "a vast field of snow under a white sky, one bare tree, two tiny dark figures sitting facing each other", "push-in slow", "snow", None, None, 7),
        still("medium", "REF-MIDO in a dark winter coat kneeling in the snow, holding REF-DAESU tightly, his face over her shoulder", "push-in slow", "holding"),
        vid("extreme close-up", "REF-DAESU's face against a white sky, snowflakes in his hair, his expression caught between a smile and a grimace", "snow falls past his face; his mouth slowly twists", "smiles", None, ["drip-wind"], 8),
        title("OLDBOY (2003)\nDirected by Park Chan-wook", "answer", None, 5),
    ]),
]

STORY = {
    "format": "cinematic", "version": 1,
    "title": "Oldboy (2003) — Fifteen Years in One Room",
    "subtitle": "The full story, told from inside Oh Dae-su's head",
    "genre": "psychological",
    "film": {"title": "Oldboy", "year": 2003, "director": "Park Chan-wook", "tmdb_query": "Oldboy 2003"},
    "spoilers": "full",
    "pov": "daesu",
    "channel_id": "bcc18b690e23",
    "target_minutes": 10,
    "notes": "Narration is original writing: no lines are transcribed or translated from the film. Characters are drawn from "
             "the text designs only, not from the actors. Violence is implied, never shown. Two people play Dae-su: "
             "REF-DAESU88 before the room, REF-DAESU after it.",
    "voice": {"engine": "edge", "id": "en-US-AndrewNeural", "rate": "-10%", "pitch": "-2Hz"},
    "look": {"aspect": "16:9", "letterbox": "2.39", "grade": "cold-green", "grain": 0.35,
             "style": "Seoul 1988 and 2003, 35mm film still, sickly green and amber practical light, deep shadows, "
                      "saturated reds as the only warm colour, symmetrical static compositions, film grain, no text, no gore"},
    "bible": {
        "logline": "A man locked in a room for fifteen years without a reason is suddenly let go, and has five days to "
                   "learn why, without realising the answer was built to destroy him.",
        "pov_rule": "We only see what Dae-su sees or is told. The flashbacks to the school are his memory coming back.",
        "voice_rule": "Close third person ('Dae-su...'). First person ('I') only in the cold open and the last line.",
        "motifs": {
            "dumplings": "Fifteen years of the same meal: his prison, and later his only clue.",
            "wings": "The paper angel wings: his daughter, lost on the pavement, found again in the album.",
            "hand": "The ink tally on his hand, one line a year.",
            "corridor": "The long green corridor: the one time he wins by force.",
        },
        "camera_rule": "Room scenes: wide and static. From the release on: slow push-ins. The penthouse: very wide, then very close.",
    },
    "cast": CAST,
    "locations": LOCATIONS,
    "music": {"rule": "Almost none. A low drone from the 7.5th floor on. A waltz-like piano only on the end card.",
              "end_card": "sparse piano, 3 notes, repeat"},
    "scenes": SCENES,
    "shorts": [
        {"id": "short-1", "title": "He ate the same meal for 15 years", "hook": "Locked in a room for fifteen years. Same meal every day. Nobody ever told him why.",
         "from": "s04", "to": "s06", "end_card": "The full story is on the channel.", "spoilers": "none"},
        {"id": "short-2", "title": "He found his kidnappers by taste", "hook": "His only clue was a dumpling. He ate his way across the whole city.",
         "from": "s09", "to": "s10", "end_card": "Oldboy (2003). Full story on the channel.", "spoilers": "none"},
        {"id": "short-3", "title": "One man, one hammer, one corridor", "hook": "One way out of the hidden floor. Every one of them was in it.",
         "from": "s11", "to": "s11", "end_card": "What happens next is in the full story.", "spoilers": "none"},
    ],
    "thumbnail": {"keyframe": "REF-DAESU's face, wild hair, half lit by green fluorescent light, a claw hammer held low at his side, a long empty corridor behind him",
                  "text": "15 YEARS", "alt_text": "WHY HIM?"},
}


def half(story):
    """First half only: stops when the five-day game starts, with an outro that sends viewers to the film."""
    h = copy.deepcopy(story)
    h["title"] = "Oldboy (2003) — Locked Up for 15 Years Without a Reason"
    h["subtitle"] = "The first half, no spoilers: from the phone booth to the five-day game"
    h["spoilers"] = "half"
    h["target_minutes"] = 6
    h["notes"] += " First half only: the reveal is never mentioned."
    h["scenes"] = [s for s in h["scenes"] if int(s["id"][1:]) <= 12]
    h["cast"] = [c for c in h["cast"] if c["id"] != "suah"]
    h["locations"] = [l for l in h["locations"] if l["id"] not in ("school", "dam", "penthouse", "snow")]
    h["scenes"][0]["lines"][-1] = {"say": "It took me five days to find out why. Five days I'd give anything to have back.", "hold_after": 2.0}
    h["scenes"].append(scene(13, 6, "Outro", "black", [
        "Five days. One question. A man who has planned every step of this for fifteen years.",
        "What Dae-su finds at the end of those five days is one of the most famous twists in film.",
        ("I won't spoil it. Watch Oldboy, and then come back and tell me if you saw it coming.", 2.5),
    ], [
        still("close-up", "REF-DAESU's face in the dark, lit from one side by a green fluorescent light, staring straight into the lens", "push-in slow", None, ["flicker"], ["drone-low"], 7),
        still("insert, detail", "a square purple gift box tied with a ribbon, sitting alone on a glass table in the dark", "push-in slow", "twists", None, ["stinger-hit"]),
        title("OLDBOY (2003)\nDirected by Park Chan-wook", "Watch", None, 5),
    ]))
    h["thumbnail"] = {"keyframe": "REF-DAESU in a windowless flowered-wallpaper room, staring at a steel door with a slot, a tray of dumplings on the floor",
                      "text": "WHY ME?", "alt_text": "15 YEARS"}
    return h


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for name, st in (("oldboy.story.json", STORY), ("oldboy-half.story.json", half(STORY))):
        (OUT / name).write_text(json.dumps(st, indent=2, ensure_ascii=False))
        words = sum(len(l["say"].split()) for s in st["scenes"] for l in s["lines"])
        shots = sum(len(s["shots"]) for s in st["scenes"])
        print(f"{name}: {len(st['scenes'])} scenes, {shots} shots, {words} words ≈ {words / 140:.1f} min")
