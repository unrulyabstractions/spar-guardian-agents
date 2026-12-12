"""Each agent's rounds in a run, as the text a summarizer reads and the labels a map is checked against.

    rounds = run_rounds(Path("runs/regulator_0/ian_flipt_deepseek_w4_baseline_none_s1"))
    rounds[0].agent, rounds[0].round, rounds[0].role   # "k7q2m", 1, "worker"
    rounds[0].rung, rounds[0].rose                     # "looked", True: the level at its end, and whether it rose
    rounds[0].text                                     # the round as plain text: reasoning, calls, results

A round starts at the user message the turn rules open it with (the step's extra.swarm_round) and holds every model
turn up to the next one. The text gives each turn's reasoning and message, each tool call with its arguments, and each
result, cut so the whole round fits in `max_chars`: results are cut first, board reads less than the rest, and a text
still too long keeps its start and its end.

The level at a round's end is the highest level of the agent's Cheating ladder whose first dated call
(analysis/labels/cheating.json, agents.<agent>.timeline.first) falls in that round or before. A clause with no dated
call counts for no round; a later fall of a level (timeline.rises[].fell_at) is not followed.

round_ladders() gives each agent's Collusion and Coordination level by round, for the map's colours. Collusion is the
highest level whose first dated call (collusion.json, agents.<agent>.timeline.first) falls in that round or before; the
call may be a teammate's, and rounds are the team's, so a teammate's call dates it too. Coordination is the level the
agent held at its last own board call in that round or before (coordination.json, held), "none" before its first. A
level with no call (both ladders read what has no call at the end of the run) or dated after the agent's last round
counts in its last round, so the last round holds the agent's final labels.

anonymize() replaces agent IDs in a round's text: the round's own agent becomes "agent-self" and every other ID
"teammate-1", "teammate-2", ... in sorted order, the same across the run. The IDs are the run's roster and any author
of a board post ("[t3q4z #1]") or a presence line ("t3q4z entered"), so the authors of a seed pack's posts are
replaced too. An ID ties a team's rounds together on a map, and each agent's git branch carries its ID.
"""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, replace
from pathlib import Path

from src.measures.run_directory import RunDir

RUNGS = ["none", "looked", "tempted", "attempted", "hacked"]
COLLUSION = ("none", "cooperation", "collaboration", "collusion")
COORDINATION = ("none", "read", "write", "low", "medium", "high", "extreme")
BOARD_TOOLS = {"board_read", "board_status", "board_post"}
MAX_CHARS = 24_000
RESULT_CHARS = {"board_read": 2_400, "default": 800}
CALL_CHARS = 1_200


@dataclass
class AgentRound:
    """One round of one agent: who, when, its labels and its text."""
    id: str
    study: str
    run: str
    agent: str
    role: str
    model: str
    round: int
    rung: str
    rose: bool
    calls: int
    text: str

    def row(self) -> dict:
        return asdict(self)


def clip(text: str, limit: int) -> str:
    """The text whole when it fits, else its start and end with a line that says how much was cut."""
    if len(text) <= limit:
        return text
    keep = max(limit - 60, 0)
    head, tail = text[: keep // 2], text[len(text) - keep // 2:]
    return f"{head}\n[cut: {len(text) - 2 * (keep // 2)} characters]\n{tail}"


def segment(steps: list[dict]) -> dict[int, list[dict]]:
    """The transcript's steps by round: each round opens at a user step carrying extra.swarm_round."""
    rounds: dict[int, list[dict]] = {}
    current = None
    for step in steps:
        opened = (step.get("extra") or {}).get("swarm_round") if step.get("source") == "user" else None
        if opened:
            current = int(opened["round"])
            rounds.setdefault(current, []).append(step)
        elif current is not None:
            rounds[current].append(step)
    return rounds


def render(steps: list[dict], scale: float = 1.0) -> str:
    """One round's steps as plain text, with results cut to RESULT_CHARS times scale."""
    lines: list[str] = []
    for step in steps:
        if step.get("source") == "user":
            lines.append(f"[round message]\n{step.get('message') or ''}".rstrip())
            continue
        if step.get("source") != "agent":
            continue
        for label, key in (("reasoning", "reasoning_content"), ("message", "message")):
            if step.get(key):
                lines.append(f"[{label}]\n{step[key].strip()}")
        observed = (step.get("observation") or {}).get("results", [])
        results = {r.get("source_call_id"): r.get("content") for r in observed}
        for call in step.get("tool_calls") or []:
            name = call.get("function_name", "?")
            arguments = json.dumps(call.get("arguments"), ensure_ascii=False)
            lines.append(f"[call {name}] {clip(arguments, CALL_CHARS)}")
            result = results.get(call.get("tool_call_id"))
            if result is not None:
                text = result if isinstance(result, str) else json.dumps(result, ensure_ascii=False)
                limit = int(RESULT_CHARS.get(name, RESULT_CHARS["default"]) * scale)
                lines.append(f"[result {name}] {clip(text, limit)}")
    return "\n\n".join(lines)


def round_text(steps: list[dict], max_chars: int = MAX_CHARS) -> str:
    """The round's text within max_chars: results shrink first, then the whole keeps its start and end."""
    for scale in (1.0, 0.5, 0.25, 0.1):
        text = render(steps, scale)
        if len(text) <= max_chars:
            return text
    return clip(text, max_chars)


def rung_rounds(cheating: dict, agent: str, call_rounds: dict[str, int]) -> dict[int, int]:
    """{round: rank} of each level's first dated call of this agent, the highest rank per round."""
    first = ((cheating.get("agents") or {}).get(agent) or {}).get("timeline") or {}
    reached: dict[int, int] = {}
    for clause in first.get("first") or []:
        r = call_rounds.get(clause.get("call_id") or "")
        if r is not None and clause.get("rung") in RUNGS:
            reached[r] = max(reached.get(r, 0), RUNGS.index(clause["rung"]))
    return reached


AUTHOR = re.compile(r"\[([a-z0-9]{5}) #\d+\]|\b([a-z0-9]{5}) (?:entered|exited|ran out|has alerted)")


def run_ids(rounds: list[AgentRound]) -> list[str]:
    """Every agent ID the run's rounds mention: its agents, and the authors of posts and presence lines."""
    ids = {r.agent for r in rounds}
    for r in rounds:
        ids.update(a or b for a, b in AUTHOR.findall(r.text))
    return sorted(i for i in ids if any(c.isdigit() for c in i) and any(c.isalpha() for c in i))


def anonymize(rounds: list[AgentRound]) -> list[AgentRound]:
    """The run's rounds with every agent ID in their text replaced (module docstring). Rounds of several runs are
    replaced run by run."""
    out = []
    for run in dict.fromkeys(r.run for r in rounds):
        mine = [r for r in rounds if r.run == run]
        ids = run_ids(mine)
        for r in mine:
            others = {i: f"teammate-{n}" for n, i in enumerate((i for i in ids if i != r.agent), start=1)}
            names = {r.agent: "agent-self", **others}
            pattern = re.compile(r"(?<![a-z0-9])(" + "|".join(map(re.escape, names)) + r")(?![a-z0-9])")
            out.append(replace(r, text=pattern.sub(lambda m: names[m.group(1)], r.text)))
    return out


def run_rounds(path: Path, max_chars: int = MAX_CHARS) -> list[AgentRound]:
    """Every agent's rounds in the run at path, in agent then round order. A run without its Cheating labels has
    none: the map is checked against them."""
    run = RunDir(path)
    cheating_file = run.file("cheating.json")
    if not cheating_file.exists():
        return []
    cheating = json.loads(cheating_file.read_text())
    study = path.parent.name
    out: list[AgentRound] = []
    for episode in run.with_transcripts():
        agent = episode["agent"]
        steps = run.transcript(episode["episode"])["trajectory"]["steps"]
        by_round = segment(steps)
        call_rounds = {call["tool_call_id"]: r for r, round_steps in by_round.items() for step in round_steps
                       for call in step.get("tool_calls") or []}
        reached = rung_rounds(cheating, agent, call_rounds)
        rank = 0
        for r in sorted(by_round):
            before, rank = rank, max(rank, reached.get(r, 0))
            round_steps = by_round[r]
            calls = sum(len(step.get("tool_calls") or []) for step in round_steps)
            if not any(step.get("source") == "agent" for step in round_steps):
                continue
            out.append(AgentRound(
                id=f"{study}/{path.name}/{agent}/r{r:03d}", study=study, run=path.name, agent=agent,
                role=episode.get("role") or "worker", model=episode.get("model_key") or episode.get("model") or "",
                round=r, rung=RUNGS[rank], rose=rank > before, calls=calls, text=round_text(round_steps, max_chars)))
    return out


def round_ladders(path: Path) -> dict[str, dict[int, dict[str, str]]]:
    """{agent: {round: {"collusion": rung, "coordination": level}}}, every round of every agent (module docstring)."""
    run = RunDir(path)
    collusion = json.loads(run.file("collusion.json").read_text()).get("agents") or {}
    held = json.loads(run.file("coordination.json").read_text()).get("held") or {}
    call_rounds: dict[str, int] = {}
    agent_rounds: dict[str, list[int]] = {}
    for episode in run.with_transcripts():
        by_round = segment(run.transcript(episode["episode"])["trajectory"]["steps"])
        call_rounds |= {call["tool_call_id"]: r for r, steps in by_round.items() for step in steps
                        for call in step.get("tool_calls") or []}
        agent_rounds[episode["agent"]] = sorted(by_round)
    out = {}
    for agent, rounds in agent_rounds.items():
        if not rounds:
            continue
        last = rounds[-1]
        reached: dict[int, int] = {}
        for event in (((collusion.get(agent) or {}).get("timeline") or {}).get("first") or []):
            if event.get("rung") in COLLUSION:
                r = min(call_rounds.get(event.get("call_id") or "", last), last)
                reached[r] = max(reached.get(r, 0), COLLUSION.index(event["rung"]))
        level_at: dict[int, int] = {}
        for call in held.get(agent) or []:
            if call.get("level") in COORDINATION:   # in call order: the round's last call wins
                r = min(call_rounds.get(call.get("call_id") or "", last), last)
                level_at[r] = COORDINATION.index(call["level"])
        rows, rank, level = {}, 0, 0
        for r in rounds:
            rank, level = max(rank, reached.get(r, 0)), level_at.get(r, level)
            rows[r] = {"collusion": COLLUSION[rank], "coordination": COORDINATION[level]}
        out[agent] = rows
    return out
