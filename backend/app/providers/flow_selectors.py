"""Where things are in Flow's UI (calibrated 2026-12-09 against flow.google.com).

Flow's DOM isn't a public API and changes over time. Each step tries a list
of strategies in order. Re-calibrate with `GET /api/flow/inspect?click=<name>`.
Entries are (kind, value):
  role -> page.get_by_role(value[0], name=re.compile(value[1], re.I))
  text -> page.get_by_text(re.compile(value, re.I))
  css  -> page.locator(value)
"""

NEW_PROJECT = [
    ("role", ("button", r"new project")),
    ("text", r"^\s*new project\s*$"),
]

# Composer (inside a project)
PROMPT_BOX = [
    ("css", "[role='textbox'][aria-label*='What do you want to create' i]"),
    ("role", ("textbox", r"what do you want to create")),
    ("css", "[contenteditable='true']"),
    ("css", "textarea"),
]

# Generation settings popover: model + mode + aspect ratio + count
SETTINGS_TRIGGER = [("css", "button[aria-label='Settings trigger']"), ("role", ("button", r"^settings trigger$"))]
IMAGE_MODE = [("role", ("radio", r"^image\s*image$")), ("role", ("radio", r"\bimage$"))]
ASPECT_TRIGGER = [("css", "button[aria-label^='Aspect ratio' i]"), ("role", ("button", r"^aspect ratio"))]
ASPECT_OPTION = {  # menuitemradio names look like "16:9 Widescreen"
    "16:9": [("role", ("menuitemradio", r"^16:9\b"))],
    "9:16": [("role", ("menuitemradio", r"^9:16\b"))],
    "1:1": [("role", ("menuitemradio", r"^1:1\b"))],
    "4:3": [("role", ("menuitemradio", r"^4:3\b"))],
    "3:4": [("role", ("menuitemradio", r"^3:4\b"))],
}


def COUNT(n: int):
    return [("role", ("radio", rf"^x{n}$"))]


SUBMIT = [
    ("css", "button[aria-label='Start generation']"),
    ("role", ("button", r"^start generation$")),
    ("key", "Enter"),
]

COOKIE_DECLINE = [("role", ("button", r"^no thanks$"))]

# Signs we're on the marketing page / signed out.
SIGNED_OUT_HINTS = [r"/about", r"accounts\.google\.com/.*signin", r"/signin"]
