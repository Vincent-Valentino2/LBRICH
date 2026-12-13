from __future__ import annotations

from typing import Any

from app.assets import project_dir, save_asset
from app.db import session_scope
from app.jobs import JobContext, handler
from app.models import ImageStyle
from app.providers import local_image
from app.providers.flow import flow
from app.schemas import AssetOut
from app.styles_seed import compose_prompt


def _prompt(params: dict[str, Any]) -> tuple[str, str | None, str | None]:
    style_id = params.get("style_id")
    aspect = params.get("aspect_ratio")
    if style_id:
        with session_scope() as db:
            style = db.get(ImageStyle, style_id)
            if style:
                return compose_prompt(style.prompt_template, params["subject"]), style_id, aspect or style.aspect_ratio
    return params["subject"], None, aspect


@handler("images.flow", queue="browser")
def generate_with_flow(ctx: JobContext, params: dict[str, Any]) -> dict[str, Any]:
    prompt, style_id, aspect = _prompt(params)
    out_dir = project_dir(ctx.project_id or "_shared", "images")
    paths = flow.generate(prompt, params.get("count", 2), aspect, out_dir, on_progress=ctx.progress)
    assets = [
        save_asset(project_id=ctx.project_id or "_shared", kind="image", source="flow", path=p, prompt=prompt, style_id=style_id)
        for p in paths
    ]
    return {"assets": [AssetOut.model_validate(a).model_dump(mode="json") for a in assets]}


@handler("images.local", queue="media")
def generate_locally(ctx: JobContext, params: dict[str, Any]) -> dict[str, Any]:
    prompt, style_id, _ = _prompt(params)
    out_dir = project_dir(ctx.project_id or "_shared", "images")
    assets = []
    for i in range(params.get("count", 1)):
        ctx.progress(10 + 80 * i / params.get("count", 1), "Painting placeholder scene")
        p = local_image.generate(f"{prompt}#{i}", out_dir / f"local-{ctx.job_id}-{i}.jpg", palette_key=params.get("palette"))
        assets.append(save_asset(project_id=ctx.project_id or "_shared", kind="image", source="local", path=p, prompt=prompt, style_id=style_id))
    return {"assets": [AssetOut.model_validate(a).model_dump(mode="json") for a in assets]}
