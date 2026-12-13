"""Built-in image styles. Users can add their own through the API."""

BUILTIN_STYLES: list[dict] = [
    # Lo-fi / illustration
    {"id": "lofi-anime", "name": "Lo-fi Anime", "category": "Illustration",
     "prompt_template": "{subject}, lofi anime illustration, soft warm lighting, cozy atmosphere, detailed background, muted pastel palette, clean line art"},
    {"id": "painterly-anime", "name": "Painterly Anime", "category": "Illustration",
     "prompt_template": "{subject}, hand-painted anime background art, lush watercolor and gouache textures, soft clouds, nostalgic summer feeling"},
    {"id": "pixel-art", "name": "Pixel Art", "category": "Illustration",
     "prompt_template": "{subject}, detailed 16-bit pixel art, limited palette, crisp pixels, retro game scene, atmospheric lighting"},
    {"id": "flat-vector", "name": "Flat Vector", "category": "Illustration",
     "prompt_template": "{subject}, flat vector illustration, bold simple shapes, minimal gradients, modern editorial style"},
    {"id": "storybook", "name": "Storybook", "category": "Illustration",
     "prompt_template": "{subject}, children's storybook illustration, colored pencil and soft paint, whimsical and warm"},
    {"id": "comic-ink", "name": "Comic Ink", "category": "Illustration",
     "prompt_template": "{subject}, graphic novel panel, bold black ink lines, halftone shading, dramatic composition"},
    # Painting
    {"id": "oil-painting", "name": "Oil Painting", "category": "Painting",
     "prompt_template": "{subject}, impressionist oil painting, visible brush strokes, rich textured canvas, golden light"},
    {"id": "watercolor", "name": "Watercolor", "category": "Painting",
     "prompt_template": "{subject}, loose watercolor painting, soft bleeding edges, paper texture, airy and light"},
    # Photo / cinematic
    {"id": "cinematic-photo", "name": "Cinematic Photo", "category": "Photo",
     "prompt_template": "{subject}, cinematic film still, 35mm, shallow depth of field, moody color grade, volumetric light"},
    {"id": "film-grain", "name": "Vintage Film", "category": "Photo",
     "prompt_template": "{subject}, vintage 1990s film photograph, kodak portra colors, natural grain, soft flash"},
    {"id": "dark-horror", "name": "Dark Horror", "category": "Photo",
     "prompt_template": "{subject}, eerie horror atmosphere, desaturated, heavy fog, low key lighting, unsettling, cinematic"},
    # 3D / stylized
    {"id": "isometric-3d", "name": "Isometric 3D Diorama", "category": "3D",
     "prompt_template": "{subject}, isometric 3D diorama, miniature tilt-shift, soft global illumination, clay-like materials"},
    {"id": "claymation", "name": "Claymation", "category": "3D",
     "prompt_template": "{subject}, stop-motion claymation style, handmade plasticine textures, warm studio lighting"},
    {"id": "vaporwave", "name": "Vaporwave / Synth", "category": "3D",
     "prompt_template": "{subject}, vaporwave synthwave aesthetic, neon pink and cyan, retro grid, glowing sunset, 80s"},
    # Documentary
    {"id": "historical-painting", "name": "Historical Painting", "category": "Painting",
     "prompt_template": "{subject}, classical historical oil painting, museum quality, dramatic chiaroscuro"},
    {"id": "infographic", "name": "Clean Explainer", "category": "Illustration",
     "prompt_template": "{subject}, clean explainer illustration, simple iconography, bright solid background, high clarity"},
]


def compose_prompt(template: str, subject: str) -> str:
    subject = subject.strip().rstrip(",.")
    if "{subject}" in template:
        return template.replace("{subject}", subject)
    return f"{subject}, {template}"
