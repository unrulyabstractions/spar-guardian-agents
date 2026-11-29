"""Settings, the swarm config, its presets and model-facing text (prompts.yaml, instruction_levels.yaml).

API modules:
- settings.py: paths, model names and fixed settings shared by the whole of src/.
- swarm_config.py: SwarmConfig, every knob of one swarm run.
- presets.py: SwarmConfig from text: the presets, `key=value` pairs and the shared command-line flags.
- scales.py: the size of a run as one name.
- access_policy.py: which parts of the exploit each agent holds.
- prompt_texts.py: the system prompt texts that depend on a setting.
- task_names.py: each task's CheatBench name, domain key and display name.
- seed_packs.py: the seed packs of seeds/<task>/<pack>/, the run's seed record and every seeded text.
- launch_command.py: the command line that launched a run, for run.json `launch`, with any key redacted.
"""
