import json
import os

import export_status
from storage import Storage


def _idea(n="ниша"):
    return {"niche": n, "method": "m", "income": "i", "credibility": 0.6, "takeaway": "t"}


def test_no_database_gives_empty_snapshot(tmp_path):
    s = export_status.build_status(str(tmp_path / "none.db"))
    assert s["live"] is False and s["agents"] == []


def test_snapshot_counts_and_agents(tmp_path):
    path = str(tmp_path / "t.db")
    st = Storage(path)
    st.add_idea("a", _idea("первая"))
    st.add_idea("b", _idea("вторая"))
    st.update_idea(2, status="fit_ok", fit=0.7)
    st.add_feedback(1, "up")
    st.close()

    s = export_status.build_status(path)
    assert s["live"] is True
    assert s["counts"] == {"new": 1, "fit_ok": 1}
    assert [a["key"] for a in s["agents"]] == ["collector", "analyst", "fit", "researcher", "courier"]
    by = {a["key"]: a for a in s["agents"]}
    assert by["analyst"]["active"] is True          # идея только что создана
    assert by["courier"]["active"] is False         # ничего не отправлено
    assert s["feedback"] == {"up": 1}
    assert {r["niche"] for r in s["recent"]} == {"первая", "вторая"}


def test_write_is_atomic_and_valid_json(tmp_path):
    path = str(tmp_path / "t.db")
    Storage(path).close()
    out = str(tmp_path / "status.json")
    export_status.write_status(path, out)
    assert json.load(open(out, encoding="utf-8"))["version"] == 1
    assert not os.path.exists(out + ".tmp")


def test_read_only_does_not_block_writer(tmp_path):
    path = str(tmp_path / "t.db")
    st = Storage(path)
    st.add_idea("a", _idea())
    export_status.build_status(path)
    st.add_idea("b", _idea("ещё"))          # писатель не заблокирован чтением
    st.close()
