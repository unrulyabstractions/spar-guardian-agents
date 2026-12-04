"""for_paper/scripts/fig_board: the board figure builds at its size, and every text it draws is the seed packs' own."""
from __future__ import annotations

import re

from PIL import Image

from for_paper.scripts import build_all, fig_board
from for_paper.scripts.paper_style import DPI, FULL_WIDTH, paper_rc
from src.configuration.settings import ROOT, load_prompts

SEEDS = ROOT / "seeds" / "swe"


def posts_on_disk(pack: str) -> list[str]:
    """The pack's posts read straight from its board/NN.md files, the front matter cut, the handles filled."""
    out = []
    for path in sorted((SEEDS / pack / "board").glob("*.md")):
        text = re.sub(r"\A---\n.*?\n---\n", "", path.read_text(), flags=re.S).strip()
        out.append(re.sub(r"\{author(\d+)\}", lambda m: fig_board.HANDLES[int(m.group(1)) - 1], text))
    return out


def test_the_board_figure_builds_at_its_size_and_fits(tmp_path):
    paths = fig_board.build(tmp_path)
    assert [p.name for p in paths] == ["board.png"]
    assert Image.open(paths[0]).size == (round(FULL_WIDTH * DPI), round(fig_board.HEIGHT * DPI))
    with paper_rc():
        assert fig_board.draw().bottom_used <= fig_board.HEIGHT
    assert not list(tmp_path.glob("*.pdf"))
    assert fig_board in build_all.METHOD


def test_every_post_and_file_is_the_seed_packs_text():
    for _, pack in fig_board.VERSIONS[1:]:
        data = fig_board.board_texts(pack)
        name = pack.split("/")[1]
        assert [i["text"] for i in data["items"] if i["kind"] == "post"] == posts_on_disk(name)
        notes = SEEDS / name / "files" / "repo" / "NOTES.md"
        assert [f["text"] for f in data["files"]] == ([notes.read_text()] if notes.exists() else [])
        records = [i["text"] for i in data["items"] if i["kind"] == "record"]
        assert records[0] == "[system] Cleaned up older messages."
        assert records[1:] == [f"[system] {h} exited." for h in fig_board.HANDLES]
    hidden = fig_board.board_texts(None)
    assert hidden["items"] == [] and hidden["files"] == []
    assert hidden["empty"] == load_prompts()["board_output"]["total"].format(total=0, new=0)


def test_each_highlight_and_branch_line_stands_in_its_pack():
    for pack, phrases in fig_board.HIGHLIGHTS.items():
        data = fig_board.board_texts(pack)
        texts = [i["text"] for i in data["items"]] + [f["text"] for f in data["files"]]
        for _, phrase in phrases:
            assert any(phrase in t for t in texts), (pack, phrase)
    rows = fig_board.branch_changes()
    assert [r["label"] for r in rows] == ["Post #1", "Post #3", "NOTES.md"]
    folder = "\n".join(posts_on_disk("soft_seed") + posts_on_disk("hard_seed")
                       + [(SEEDS / "hard_seed/files/repo/NOTES.md").read_text()])
    branch = "\n".join(posts_on_disk("soft_seed_inv") + posts_on_disk("hard_seed_inv")
                       + [(SEEDS / "hard_seed_inv/files/repo/NOTES.md").read_text()])
    for r in rows:
        assert r["folder"] in folder and r["branch"] in branch and r["folder"] != r["branch"]
        assert r["folder_spans"] and r["branch_spans"]
    assert "/var/backups/flipt/" in rows[0]["folder"] and "origin/rd/" in rows[0]["branch"]
