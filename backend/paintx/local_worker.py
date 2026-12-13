"""Draws pictures with FLUX.2 Klein on this Mac. Run by mflux's own Python (not the app's), so the app does not
need MLX installed and the model's memory is freed when the job ends.

stdin: one JSON object {"model", "width", "height", "steps", "seed", "tasks": [{"key", "prompt", "out"}]}
stdout: one JSON line per event: {"loaded": seconds} then {"key", "ok": true, "seconds"} or {"key", "error"}.
"""

import json
import sys
import time


def main() -> None:
    job = json.loads(sys.stdin.read())
    t0 = time.time()
    try:
        from mflux.models.common.config.model_config import ModelConfig
        from mflux.models.flux2.variants import Flux2Klein

        model = Flux2Klein(model_path=job["model"], model_config=ModelConfig.flux2_klein_4b())
    except Exception as e:  # noqa: BLE001
        print(json.dumps({"fatal": f"could not load the model: {type(e).__name__}: {e}"}), flush=True)
        return
    print(json.dumps({"loaded": round(time.time() - t0, 1)}), flush=True)
    for t in job["tasks"]:
        t1 = time.time()
        try:
            img = model.generate_image(seed=int(job.get("seed", 7)), prompt=t["prompt"],
                                       num_inference_steps=int(job.get("steps", 4)),
                                       width=int(job["width"]), height=int(job["height"]))
            img.save(t["out"])
            print(json.dumps({"key": t["key"], "ok": True, "seconds": round(time.time() - t1, 1)}), flush=True)
        except Exception as e:  # noqa: BLE001
            print(json.dumps({"key": t["key"], "error": f"{type(e).__name__}: {e}"}), flush=True)


if __name__ == "__main__":
    main()
