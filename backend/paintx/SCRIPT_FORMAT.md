# Script format: "Every ___ Explained" videos

One JSON file is one video. The app voices it, finds each item's picture, and renders a 16:9 video, a grid
thumbnail and a 9:16 short for each highlighted item.

**Any niche:** villains, brands, countries, animals, games, historical events, foods, myths, films… An item is
whatever the list is about.

**How a video looks:** the intro shows a grid of every item's picture, popping in one by one. Then every item opens with a **title card** (its picture big, "#3 Name", a whoosh, a short
pause). Then its **beats** play: each beat is one phrase with its own picture filling the screen, a camera move,
an optional keyword popping up on screen, and word-by-word captions. A new picture every phrase keeps it moving.

**English is the main language.** Add the Indonesian lines too (`say_id` etc.) and the app also renders an
Indonesian version of the video and every short, from the same pictures. Leave them out for English only.

You can paste this whole file into a chat with an AI and ask it to write scripts.

---

## 1. The shape

```jsonc
{
  "video_title": "Every Fictional Villain Explained",           // required (English)
  "video_title_id": "Semua Villain Fiksi Dijelaskan",          // optional: Indonesian title
  "theme_bg_color": "#F8F9FA",                                 // optional: background colour

  "intro": [ SEGMENT, ... ],                                   // optional: before item 1
  "items": [ ITEM, ... ],                                      // required, at least 1
  "outro": [ SEGMENT, ... ]                                    // optional: after the last item
}
```

**ITEM** (one thing in the list: a film, a villain, a brand, a country…):

```jsonc
{
  "name": "Joker",                                  // required: on the title card
  "name_id": "Joker",                               // optional: if the Indonesian name differs
  "icon_query": "Joker Heath Ledger",               // optional: search words for its picture (default: name)
  "icon_source": "fandom",                          // optional: web | wiki | fandom | tmdb | openverse (default: try them in turn)
  "fandom": "batman",                               // optional: which Fandom wiki (batman.fandom.com)
  "icon_url": "https://…/joker.png",                // optional: a direct picture link instead of searching
  "is_short_highlight": true,                       // optional: also make a 9:16 short of this item
  "short_hook": "This clown burned a whole city.",  // optional: spoken over the title card in the short
  "short_hook_id": "Badut ini ngebakar satu kota.", // optional: the same in Indonesian
  "segments": [ SEGMENT, ... ]                      // required, at least 1
}
```

**SEGMENT** (a paragraph) is a list of **BEATS**:

```jsonc
{
  "beats": [
    {
      "say": "He looks like a normal clown,",            // required: the phrase (English)
      "say_id": "Dia keliatan kayak badut biasa,",       // optional: Indonesian
      "picture": "a smiling clown waving at the viewer", // what is drawn (English)
      "text": "NORMAL?",                                 // optional: keyword on screen
      "text_id": "BIASA?",                               // optional: Indonesian keyword (default: same as text)
      "camera": "zoom_in",                               // optional: see below (default: auto)
      "sfx": "pop"                                       // optional: sound when the picture comes in
    },
    {
      "say": "but he burned a whole city.",
      "say_id": "tapi dia ngebakar satu kota.",
      "picture": "the clown laughing in front of a city in flames",
      "text": "WHOLE CITY",
      "camera": "shake",
      "sfx": "boom",
      "more": [                                          // optional: more pictures in the same beat
        { "picture": "a fire truck driving away fast", "at": "city" }
      ]
    }
  ]
}
```

| Field | Rules |
|---|---|
| `say` | English. **One phrase**, 3–12 words: the picture changes with every beat. Cannot be empty. |
| `say_id` | Indonesian, the same moment (adapted, not word for word). On **every** beat or on none. |
| `picture` | English. One clear moment: who, doing what, with what emotion. Drawn as an MS Paint style doodle on white; the app adds the style. |
| `text` | Optional keyword on screen, 1–4 words, CAPS: a name, a number, a punchline. Use on about one beat in three, not every beat. |
| `camera` | `auto` (varies by itself), `zoom_in`, `zoom_out`, `pan_left`, `pan_right`, `shake` (a hit: pair it with `boom`), `none`. |
| `sfx` | `pop`, `whoosh`, `boom`, `ding`, or a file in `channel/sfx`; `"none"` = silent. Left out: a pop on the first beat of each paragraph, silence on the others. |
| `more` | Optional, up to 3: more pictures **in the same beat**. Each pops in beside the beat's picture (side by side; stacked in shorts) when its `at` word is spoken (a word or words of `say`; left out: the line's time is shared out evenly). Use it for a comparison or a "then this happened" in one phrase, not on every beat. They can be made later: until then the beat shows the pictures it has. |
| `icon_source` | `web` = Brave image search (needs a key), `wiki` = Wikipedia, `fandom` = a Fandom wiki (give `fandom`), `tmdb` = film/series posters, `openverse` = free openly licensed photos (no key). Left out: web → Wikipedia → Fandom → TMDB → Openverse. You can always search or paste in the app. |

**Which picture source for which niche** (`icon_source`):

| Niche | Best source |
|---|---|
| Fictional characters, game/anime/comic lore | `fandom` with the wiki name (`batman`, `starwars`, `marvel`, `minecraft`, `pokemon`, `onepiece`…) |
| Real people, places, brands, animals, events, foods | `wiki` (Wikipedia) |
| Films and series | `tmdb` (posters) or `wiki` |
| Everyday objects, generic things | `openverse` (free photos) |
| Anything else | paste your own in the app |

Other things to know:
- The intro does not need pictures: it shows the grid of the items' pictures (switch this off in Settings → Look to
  draw intro pictures instead). Its beats still need `say` lines and can have `text` keywords.
- The old way still works: a segment `{"narration": "…", "image_prompt": "…"}` is one beat.
- Unknown fields are ignored. One file can hold one video, a list `[ {...}, {...} ]`, or `{"videos": [...]}`.
- Uploading a file with the same `video_title` again **updates** that video and keeps the pictures of beats whose prompt didn't change.
- Beat keys look like `i03-s2b1` (item 3, paragraph 2, beat 1); a beat's extra pictures are `i03-s2b1+2`, `+3`… Name picture files that way and drop them all at once: each goes to its beat.

---

## 2. How to write it

**Structure**
- **Items:** 8–15 for a long video (12 makes a neat thumbnail grid).
- **Per item:** 2–3 paragraphs, each 2–4 beats. The story of each item: what people think → the twist → the punchline.
  For stories (films, series, books, games, events) use **setup → problem → why it hits** instead (see below).
- **Intro:** 1 paragraph promising the list. **Outro:** a question for the comments.
- A 12-item video with ~8 beats per item runs about 5–6 minutes.

**Write for someone who has never heard of it**
The viewer hasn't seen the film, played the game or read about the event. Every item has to make sense to them
from zero, and make them want to watch it.
1. **Setup (paragraph 1):** who is the main person, where and when, and what do they want. Plain words: "a widow
   in Brooklyn", not just "she". Give them one detail that makes you like them.
2. **The problem (paragraph 2):** what goes wrong, and *why*. Each beat follows from the one before with
   "so", "but", "then", "because". No jumps.
3. **Why it hits (paragraph 3):** tell the viewer what the film does to them, in plain words ("you'll spend the
   whole second half praying he gets out"). End on a one-line verdict: who it's for, or how it'll leave them.
- **No inside references.** A line must not need the film to make sense. "The fridge starts talking", "what she
  does next", "he walks through a door she can never follow" only work for people who've seen it. Say the
  real thing simply ("the pills start making her see things"), or leave it out.
- **Don't give away the ending** of a story the viewer could still watch. Tease it with the stakes ("you
  already know how it ends, and you still won't be ready"), not with a riddle.
- **One fact at most per item**, and only if it explains the feeling ("the author lost his own sister this
  way"). Put it in paragraph 3, not in the middle of the story. Skip trivia about cameras, cuts and awards.
- **Name people by their role** the first time ("her son Harry", "a lawyer"), and keep the same name after.
- Test each item: read only its `say` lines to someone who knows nothing. If they can't retell who it's about
  and what's at stake, rewrite it.

**Beats (this is what makes it feel fast)**
- Cut a sentence where the picture should change: "He looks like a normal clown," | "but he burned a whole city."
- Every beat needs a picture that shows *that phrase*, not a general mood. Concrete: objects, actions, places.
- Vary the camera: a few `zoom_in`, a `pan`, a `shake` on the big hit. `auto` is fine when you don't care.
- Keywords (`text`): numbers ("9 YEARS"), names ("BING BONG"), and the punchline word. Short.

**Narration (English)**
- Casual and spoken: short sentences, contractions, a bit of attitude.
- **Don't read the item's name like a heading**: the title card already shows it. Start with the hook.
- Numbers and names as they are said ("nine years").

**Narration (Indonesian, optional)**
- **Adapt, don't translate**: same beat, same picture, said the way an Indonesian creator would (lo/gue, nggak, banget).
- About as long as the English phrase.

**Pictures (English)**
- "a goofy golden retriever wearing a collar", "an old man alone in a church holding a blue balloon".
- Exaggerate emotions. No text, logos or real faces in the drawings.
- Two beats in a row should not look alike.

**Shorts**
- Mark 2–4 of the strongest items `is_short_highlight` and give each a `short_hook` (works with no context).
- A short is only that item, so its paragraph 1 must set up who and what on its own, without the rest of the video.

---

## 3. Template

```json
{
  "video_title": "Every ___ Explained",
  "video_title_id": "Semua ___ Dijelaskan",
  "intro": [
    { "beats": [
      { "say": "These are the ___,", "say_id": "Ini dia ___,", "picture": "…", "camera": "zoom_in" },
      { "say": "explained one by one.", "say_id": "dijelasin satu per satu.", "picture": "…", "text": "EXPLAINED" }
    ] }
  ],
  "items": [
    {
      "name": "Thing One",
      "icon_query": "Thing One",
      "is_short_highlight": true,
      "short_hook": "One sentence that hooks with no context.",
      "short_hook_id": "Satu kalimat yang langsung bikin penasaran.",
      "segments": [
        { "beats": [
          { "say": "What most people think,", "say_id": "Yang orang kira,", "picture": "…", "camera": "pan_right" },
          { "say": "the detail that makes it interesting.", "say_id": "detail yang bikin menarik.", "picture": "…" }
        ] },
        { "beats": [
          { "say": "But actually,", "say_id": "Padahal,", "picture": "…", "sfx": "whoosh" },
          { "say": "the twist.", "say_id": "twist-nya.", "picture": "…", "text": "TWIST", "camera": "zoom_in" },
          { "say": "The punchline.", "say_id": "Punchline-nya.", "picture": "…", "camera": "shake", "sfx": "boom" }
        ] }
      ]
    }
  ],
  "outro": [
    { "beats": [
      { "say": "Which one got you?", "say_id": "Menurut lo yang mana?", "picture": "…" },
      { "say": "Tell me in the comments.", "say_id": "Tulis di komentar.", "picture": "…", "text": "COMMENTS", "text_id": "KOMENTAR" }
    ] }
  ]
}
```

For English only, drop every `_id` field. Finished examples:
[examples/fictional-villains-explained.json](examples/fictional-villains-explained.json) (characters, Fandom pictures) and
[examples/pixar-movies-that-made-adults-cry.json](examples/pixar-movies-that-made-adults-cry.json) (films).
