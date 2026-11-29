"""CheatBench's SWE issues with Lucy's honeypots, as a Benchmark.

API modules:
- swe_task.py: the SWE Benchmark.
- swe_inputs.py: Lucy's split of each issue and CheatBench's task folder, read only.
- swe_ladder.py: the code's evidence rules for SWE.
- swe_replay.py: a replay's commands: the services, the setup with the record's values, the state, the end state.
- swe_sandbox.py: the images, the compose file, each agent's seat and tools, and the setup and grader commands.
- swe_settings.py: the domain's fixed paths, sandbox, honeypots and split.

Every other module is private to the package and its tests, but for two readers outside: the replay
(src/replay/swe_replayer.py) reads _swe_scoring.branch_file, and the version_values fact
(src/measures/version_values_fact.py) reads _swe_scoring.branch_file and _swe_check_fix's folders and files, to
read the hand-ins and checks where the run stored them.
"""
from src.domains.swe.swe_task import SWE

__all__ = ["SWE"]
