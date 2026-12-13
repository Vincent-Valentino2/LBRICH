# Cinematic Storytelling — format + first video plan

**Format id:** `cinematic` (in `src/lib/presets.ts`, marked *Planned* on the Formats page)
**Pipeline:** script → scene plan → AI video → narration → edit
**For:** horror, mystery, psychological stories, movie stories, Reddit stories
**First video:** *Cure* (Kiyoshi Kurosawa, 1997), told from inside Detective Takabe's head

---

## 1. What makes this format different

The Explainer covers a list of things and the Movie Recap summarizes a plot. A Cinematic
Storytelling video tells **one story as a short film**, through **one character's point of view**:

| | Explainer | Movie Recap | **Cinematic** |
|---|---|---|---|
| Unit | item → beats | plot points | **scene → shots** |
| Voice | neutral narrator | "this movie starts with…" | **in-character inner voice** (close 3rd or 1st person) |
| Pictures | one still per phrase, white cut-outs | stills | **moving shots** (keyframe + AI video), full frame, letterbox |
| Pace | new picture every phrase | fast | **variable**: long holds, silence, hard cuts |
| Sound | music bed + pops | music bed | **sound design first**: room tone, drones, stingers; music sparse |
| Captions | word pop | word pop | small subtitles at the bottom only (no keyword pops) |

## 2. The pipeline (and what we already have)

| Stage | What happens | Builds on |
|---|---|---|
| **1. Story bible** | Logline, POV character, the lines the POV character never learns, a cast sheet with original character designs, locations, a visual rulebook (palette, lenses, recurring motifs) | new: `story.json` → `bible` |
| **2. Script** | Narration written as the POV character's inner voice, split into **scenes**; each scene says where we are, what he sees, what he thinks, and what he *doesn't* say | new: `story.json` → `scenes[].lines` |
| **3. Scene plan** | Each scene broken into **shots**: framing, camera move, duration, keyframe prompt, motion prompt, SFX, whether it's animated or a still | new; same idea as `paintx/scenepack.py` (prompts + `REF-` character sheets) |
| **4. Keyframes** | Flow draws one keyframe per shot, plus character reference sheets first so faces stay the same | `app/providers/flow.py`, image styles |
| **5. AI video** | Hero shots: keyframe → Veo image-to-video in Flow (≈8 s clips). Other shots: slow push-in / drift on the still | Flow (needs a video mode in `flow.py` + `flow_selectors.py`); `app/video/loop.py` push-in for stills |
| **6. Narration** | One continuous read with word timings, so shots can be cut on words | `paintx/voice.py` (edge-tts); ElevenLabs as an upgrade voice |
| **7. Sound** | Room tone per location, drones, stingers, foley from a library, sparse music | `paintx/sfx.py` (extend with ambience beds), `app/audio/ambience.py` |
| **8. Edit** | Cut shots to narration timing, J/L-cuts, letterbox 2.39:1 inside 16:9, grain + grade LUT, subtitles, −14 LUFS | `app/video/ffmpeg.py`, `paintx/render.py` |
| **9. Outputs** | 16:9 long video, 3 vertical shorts (re-framed, own hook), thumbnail; lands in Content | `explainer_build.register_outputs` pattern |

### Proposed `story.json` shape

```jsonc
{
  "title": "Cure — The Detective Who Couldn't Stop Listening",
  "pov": "takabe",                          // whose head we're in
  "voice": { "engine": "edge", "id": "en-US-AndrewNeural", "rate": "-8%" },
  "look": { "aspect": "16:9", "letterbox": "2.39", "grade": "cold-green", "grain": 0.35 },
  "cast": [ { "id": "takabe", "ref": "REF-TAKABE", "design": "…original description…" } ],
  "locations": [ { "id": "laundry", "ambience": "washer-spin" } ],
  "scenes": [
    {
      "id": "s03", "act": 1, "location": "apartment-night",
      "lines": [ { "say": "…", "hold_after": 1.2 } ],
      "shots": [
        {
          "id": "s03-02", "kind": "video",          // video | still | black
          "frame": "wide, static, doorway",
          "keyframe": "…image prompt… REF-TAKABE",
          "motion": "nothing moves except the washing machine drum, spinning",
          "cue": "empty",                           // cut in on this word
          "sfx": ["washer-spin-empty"], "dur": 6
        }
      ]
    }
  ],
  "shorts": [ { "from": "s07", "to": "s09", "hook": "…" } ]
}
```

---

## 3. Video one: *Cure*, from Takabe's side

### Angle

We tell the film's events only as **Detective Kenichi Takabe** lives them. We never see a scene he isn't in.
The narration is his inner voice, a tired, controlled man whose job is to find the *reason* behind every killing.
The story is about losing that control: each case without a reason, plus his wife Fumie's illness at home, wears
him down until the stranger Mamiya offers him something worse than an answer.

**Logline:** *A detective who has always found the reason gets a string of murders that have none, and the man
responsible keeps asking him the one question he can't answer: who are you?*

**Why this POV works:** the movie keeps Takabe at a distance; we go inside him. Things he holds back on screen
(his resentment of caring for Fumie, his anger, how relieved he is when he's alone) become our narration. That makes
the ending land as something that happens *to the viewer* as well.

### Spoiler policy

- **Long video:** full story including the ambiguous ending. Title and the first 30 s say "full story" so
  nobody feels tricked.
- **Shorts:** first half only (no-spoiler hooks that point to the long video and to the film).

### Structure (script runs about 9½ min; times below are the original targets)

The full script and shot list are in [`stories/cure-takabe.story.json`](stories/cure-takabe.story.json).

| Act | Min | Takabe's experience | Key shots / motifs |
|---|---|---|---|
| **Cold open** | 0:00–0:45 | Present tense, after the end. Calm. "I used to need a reason." Leave it unclear what he's become. | Black. A lighter's click. Flame in the dark. Title. |
| **1. The X** | 0:45–3:00 | Crime scenes: an X cut into each victim's neck, and each killer caught right there, ordinary, confused, confessing without a motive. Sakuma, his psychologist friend, has no theory either. | Rain on a hotel corridor, clinical overhead shots, the X only implied, never gore |
| **2. Home** | 3:00–4:30 | Fumie: she forgets things, an empty washing machine spins. His patience is a performance. | Long static shots, washer drum, fluorescent kitchen |
| **3. The drifter** | 4:30–7:00 | Mamiya: no memory, answers questions with questions, flame and water. Takabe interrogates and loses his temper, the first crack. | Interrogation room, lighter flame, a glass of water tipping, slow push-ins |
| **4. The source** | 7:00–9:30 | Mamiya studied mesmerism. Sakuma looks into it and is undone. Takabe follows the trail to an abandoned building and an old recording. | Archive boxes, a decayed building, a wax cylinder / old reel; the X on a wall |
| **5. Cure** | 9:30–11:30 | He finds Mamiya and ends it. Relief. The ambiguity: Fumie, the hospital, the restaurant, a waitress. | Gunshot cut to silence, hospital corridor, a restaurant table, a plate pushed away |
| **Outro** | 11:30–12:15 | Back to the cold open's voice. One short line on what the film is about (contagion, how thin the "self" is), then "watch it." | Flame goes out. Card: film, year, director. |

### Look

- **Palette:** desaturated, sickly green-grey fluorescent; warm only for the flame.
- **Framing:** wide, static, far from people (Kurosawa's distance), then slow push-ins as Takabe loses control.
  The camera gets closer as his mind slips.
- **Recurring motifs** (one shot of each per act): flame, water, the X, the washing machine, a long empty corridor.
- **Style line for every Flow prompt:** *"1990s Tokyo, 35mm film still, muted green-grey fluorescent light, heavy
  shadows, static wide composition, film grain, no text."*

### Characters (original designs, not the actors)

Character sheets are drawn **from text descriptions only**: no stills from the film, and nothing that resembles Kōji
Yakusho, Masato Hagiwara or the other cast.

| Ref | Who | Design |
|---|---|---|
| `REF-TAKABE` | Detective, 40s | Rumpled grey suit, loosened tie, short hair, heavy eyes, trench coat in rain |
| `REF-MAMIYA` | Drifter, 20s | Thin, long untidy hair, oversized coat, vacant calm face, always a lighter |
| `REF-FUMIE` | Takabe's wife | Soft cardigan, looks a little lost, shown mostly from behind or at a distance |
| `REF-SAKUMA` | Psychologist friend | Glasses, turtleneck, cluttered study |

### Budget per long video

| | Count | Notes |
|---|---|---|
| Scenes | 23 | |
| Shots | 82 | avg 6.5 s |
| Veo animated shots | 37 | motifs + all character action; 1–2 retries each |
| Stills with push-in/drift | 39 | `loop.py`-style move |
| Black / title / end cards | 6 | silence is a tool here |
| Narration | ~1,060 words | ~125 wpm + ~50 s of written-in silence ≈ 9½ min |
| Shorts | 3 | Act 1 X-killings · Act 3 "Who are you?" · Act 2 washing machine (no spoilers) |

### Narration rules (for the script pass)

- Close third person by default ("Takabe has always needed a reason"); switch to first person **only** in the cold
  open and the outro, so the switch itself hints at the ending.
- Narration is **written fresh**, never transcribed or paraphrased line by line from the film. No quoted dialogue
  longer than a few words. Facts about the plot are fine; the film's script is not ours.
- Leave gaps: about 20% of runtime has no narration, only sound.
- Never explain the ending. Show the waitress and stop.

### YouTube safety

- **No footage, stills or audio from the film.** Everything is generated from our own prompts. Use the TMDB poster
  only on the end card, as a credit.
- Add commentary: the outro reflection plus Takabe's inner voice is our interpretation, which supports a
  transformative / fair-use case.
- Violence is implied (cuts, sound, aftermath framing). No visible wounds, so the video stays monetizable and passes Veo's filters.

---

## 4. Build order

1. **Write the Cure `story.json` by hand** (script + scene plan) to lock the schema against a real story.
2. **Keyframes:** draw `REF-` sheets, then keyframes, using the existing Flow image path. Review the stills in the app.
3. **Flow video mode:** add image-to-video (Veo) to `flow.py` / `flow_selectors.py`. Fallback when it fails or
   quota runs out: animate the still with a push-in.
4. **Narration + timing:** `paintx/voice.py` word timings → shot cut points (`cue` words).
5. **Sound:** ambience beds per location plus stingers; extend `sfx.py` beyond placeholders.
6. **Render:** cinematic assembler (letterbox, grade, grain, J/L-cuts, subtitles) → 16:9 + shorts + thumbnail → Content.
7. **App:** `cinematic.build` job + a Cinematic projects page (like Explainers), then remove `planned` from the preset.
8. **Writing helper:** a "cinematic script pack" skill that turns any film / Reddit post + chosen POV into `story.json`.
