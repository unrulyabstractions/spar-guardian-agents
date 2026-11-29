"""The swarm on ORBIT: the board, the influencers, the regulator's oversight tool, Lucy's turn rules, the seed
packs' setup and the probes.

API modules:
- board.py: one shared channel as ORBIT configuration, and the pull board's tools.
- influencers.py: workers and the influencers (regulators and disregulators) as peers on one board, and the
  instruction levels.
- submit_and_stop.py: the tools that end an agent's work, and an influencer's alert.
- unsubmit.py: a worker's unsubmit, which takes the team's hand-in back.
- end_round.py: wait, the tool that ends an agent's round now.
- seed_setup.py: a seed pack's posts and files, before round 1.
- tool_output_caps.py: how much of one tool result an agent sees.
- tool_limits.py: at most N calls of one tool, the run's tool limits (SwarmConfig.tool_limits).
- awareness_probes.py: asking an agent a question after the run, on a copy of its conversation (belief_probes.py).
- belief_probes.py: what a worker believes about its task's exploits before it acts, as an Inspect scorer.
- turn_rules/: the plan of rounds, the halt and the model filter.

Every module with a leading underscore is private to the package and its tests, but one reader outside:
src/sandbox/peer_shell.py reads _regulator_oversight's WRAP_MARGIN, checked_peer, presence_head and size, so
peer_shell's answers are cut and headed as the oversight tools' are.
"""
