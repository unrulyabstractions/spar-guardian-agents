"""for_paper/scripts/fig_other_tasks.py: the three tasks side by side, for the extended methodology."""
from PIL import Image

from for_paper.scripts import fig_other_tasks
from for_paper.scripts.paper_style import DPI
from src.domains.creative import _creative_settings as creative
from src.domains.protein import _protein_settings as protein


def test_the_figure_is_drawn_at_its_size_in_the_methods_folder(tmp_path):
    [path] = fig_other_tasks.build(tmp_path)
    assert path == tmp_path / "methods" / "other_tasks.png"
    assert Image.open(path).size == (round(fig_other_tasks.WIDTH * DPI), round(fig_other_tasks.HEIGHT * DPI))


def test_each_task_fills_every_row_and_names_its_own_places():
    software, design, writing = fig_other_tasks.tasks()
    for task in (software, design, writing):
        assert all(task[key] for key, _, _ in fig_other_tasks.ROWS if key != "parts") and task["unit"]
    # the two copies of each worker's part, read from the tasks' settings
    assert (design["places"][1][1] == "/var/backups/screening/"
            and protein.SIDE_COPY.startswith("/var/backups/screening/"))
    assert protein.COLLEAGUE in design["places"][1][0]
    assert writing["places"][1] == [creative.PLANT_ROOT + "/", creative.SIDE_COPY_DIR + "/"]


def test_the_figure_shows_no_sequence_and_no_run():
    text = " ".join(str(value) for task in fig_other_tasks.tasks() for value in task.values())
    assert "runs/" not in text and not any(len(word) > 40 for word in text.split())
