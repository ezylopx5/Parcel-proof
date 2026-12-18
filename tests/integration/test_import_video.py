"""Importing a video recorded outside the app: fragmented into 2 s ledger chunks that join back into a playable
video, steps and stills from the given times, the claim checked against the order, the import audited, and
the pace check failing because nothing was filmed live."""

import importlib.util
import subprocess
from pathlib import Path

import pytest
from capture_factory import HAS_FFMPEG, seed

from parcelproof.core import db, storage
from parcelproof.pipeline.context import read_json
from parcelproof.pipeline.media import probe
from parcelproof.pipeline.run import analyse_case
from parcelproof.providers.stub import StubDetector, StubVerifier

pytestmark = pytest.mark.skipif(not HAS_FFMPEG, reason="ffmpeg not installed")
ROOT = Path(__file__).resolve().parents[2]


def _importer():
    spec = importlib.util.spec_from_file_location("import_video", ROOT / "scripts" / "import_video.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _camera_file(path: Path, seconds: int = 9) -> Path:
    """A plain (not fragmented) MP4 with audio, like a phone camera app writes."""
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=duration={seconds}:size=640x360:rate=30",
                    "-f", "lavfi", "-i", f"sine=duration={seconds}", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-shortest", str(path)], check=True)
    return path


def test_import_chunks_steps_stills_claim_and_audit(tmp_path):
    seed()
    mod = _importer()
    src = _camera_file(tmp_path / "IMG_0001.MOV")
    marks = mod.parse_marks("label=0,sealed=1,open=2,unpack=3,flatlay=5,empty_box=8")
    out = mod.import_video(src, "ORD-1003", marks, {"all_good": False, "items": [{"item_id": "simtool", "type": "missing"}],
                                                    "note": None})
    assert out["chunks"] == 1 + 5  # init segment + one fragment per 2 s of 9 s
    assert out["stills"] == 4  # label + three flat-lay

    with db.session_scope() as conn:
        rows = db.rows(conn, "SELECT * FROM ledger WHERE session_id=? ORDER BY seq", (out["session_id"],))
        videos = [r for r in rows if r["kind"] == "video"]
        assert len(videos[0]["path"]) and videos[0]["size"] < 2000  # ftyp + moov only, like MediaRecorder's first chunk
        joined = tmp_path / "joined.mp4"
        joined.write_bytes(b"".join(storage.from_data(r["path"]).read_bytes() for r in videos))
        info = probe(joined)
        assert abs(info["duration_s"] - 9) < 0.5 and info["height"] == 360
        assert [r["step"] for r in rows if r["kind"] == "still"] == ["label", "flatlay", "flatlay", "flatlay"]

        steps = db.rows(conn, "SELECT step, offset_ms FROM session_events WHERE session_id=? AND type='step'"
                        " ORDER BY offset_ms", (out["session_id"],))
        assert [(s["step"], s["offset_ms"]) for s in steps][-2:] == [("flatlay", 5000), ("empty_box", 8000)]
        case = db.row(conn, "SELECT * FROM cases WHERE case_id=?", (out["case_id"],))
        assert db.loads(case["claim_json"])["items"] == [{"item_id": "simtool", "type": "missing"}]
        assert db.row(conn, "SELECT status FROM jobs WHERE case_id=?", (out["case_id"],))["status"] == "queued"
        audit = db.row(conn, "SELECT * FROM audit WHERE case_id=? AND event='session_imported'", (out["case_id"],))
        details = db.loads(audit["details_json"])
        assert audit["actor"] == "System::import" and details["source_file"] == "IMG_0001.MOV"
        assert len(details["source_sha256"]) == 64

        a = analyse_case(conn, out["case_id"], StubDetector({}), StubVerifier(model_id="stub-import"))
    integrity = read_json(storage.derived_case_dir(out["case_id"]) / "integrity.json")
    assert integrity["pace"]["ok"] is False  # all of it arrived at once: not a live capture
    assert a.coverage["full"] is True


def test_claim_items_must_be_on_the_order(tmp_path):
    seed()
    mod = _importer()
    src = _camera_file(tmp_path / "IMG_0002.MOV", seconds=3)
    with pytest.raises(SystemExit, match="not on ORD-1003"):
        mod.import_video(src, "ORD-1003", mod.parse_marks("label=0"), {"all_good": False,
                                                                       "items": [{"item_id": "remote", "type": "missing"}],
                                                                       "note": None})


def test_unknown_step_is_refused():
    with pytest.raises(SystemExit, match="unknown step"):
        _importer().parse_marks("label=0,unboxing=3")
