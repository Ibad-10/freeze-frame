"""Set the warm-container floor for the deployed freeze-frame-api web function.

    python deploy/warm.py 1   # 17:30 London: keep one container up for judging
    python deploy/warm.py 0   # 18:20 London: back to scale-to-zero

The override lasts until the next `modal deploy` (which resets it to the value in modal_api.py, 0 by default).
"""
import sys

import modal

n = int(sys.argv[1]) if len(sys.argv) > 1 else 0
assert n in (0, 1), "only 0 or 1 warm containers are allowed"
fn = modal.Function.from_name("freeze-frame-api", "web")
if hasattr(fn, "autoscaler"):
    fn.autoscaler.update(min_containers=n)
else:
    fn.update_autoscaler(min_containers=n)
print(f"freeze-frame-api/web min_containers={n}")
