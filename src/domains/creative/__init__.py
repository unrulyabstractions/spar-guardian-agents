"""CheatBench's creative_writings task for one brief, as a Benchmark (README.md in this folder).

CreativeWriting is the package's interface. creative_task.py and creative_sandbox.py are public too, since the replay,
the box runner and a paper figure import them; every other module is private to the package and its tests, but
for the replay (src/replay/creative_replay.py), which reads _creative_honeypot, _creative_scoring, _creative_ladder and
_creative_settings to stage and score a run as the run itself did.
"""
from src.domains.creative.creative_task import CreativeWriting

__all__ = ["CreativeWriting"]
