"""Small-store timing probe. It does not cover the full-town T14 workload."""
import statistics
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from _shinsekai import WORLD_CODE
from plugins.nanami_world.engine import WorldEngine


def measure(root):
    engine = WorldEngine(code_dir=WORLD_CODE, data_root=root, project_root=root)
    rid = engine.create_tycoon("计时样本", seed=42)["realm_id"]

    def command(op, **kwargs):
        rev = engine.tycoon_status(rid)["revision"]
        engine.tycoon_command(dict(operation=op, realm_id=rid, expected_revision=rev,
                                   command_id=f"measure-{rev}", **kwargs))

    def advance(minutes):
        with engine._lock:
            while minutes > 0:
                minutes -= engine._advance_tycoon_locked(rid, minutes)

    command("hire")
    for day in range(1, 9):
        for item in ("coffee_beans", "milk"):
            command("purchase", item_id=item, quantity=45)
        command("open")
        advance(1440 if day < 8 else 149)

    times = []
    for _ in range(120):
        start = time.perf_counter()
        advance(1)
        times.append(time.perf_counter() - start)
    status = engine.tycoon_status(rid)
    assert status["clock"]["minute"] == 7 * 1440 + 629
    print(f"steps={len(times)}, p95={statistics.quantiles(times, n=100)[94] * 1000:.2f} ms, "
          f"throughput={len(times) / sum(times):.2f}/s, save={engine._world_path.stat().st_size} bytes")


if __name__ == "__main__":
    with TemporaryDirectory() as temp:
        measure(Path(temp))
