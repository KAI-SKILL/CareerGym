import concurrent.futures
from pathlib import Path
import tempfile
from shift_quality.report import build_report, atomic_write_json


def test_nested_fixture_mutation_is_private(bundle_factory):
    first, second = bundle_factory(), bundle_factory()
    first["review"]["rejected"].append({"reason": ["training"]})
    first["sites"][0]["employees"].append("E-extra")
    assert second["review"]["rejected"] == []
    assert second["sites"][0]["employees"] == ["E001", "E001"]


def test_fresh_fixture_remains_clean(site_bundle):
    assert site_bundle["review"]["rejected"] == []
    assert len(site_bundle["sites"]) == 2
    assert [build_report(site["rows"])["summary"]["worked_minutes"] for site in site_bundle["sites"]] == [60, 30]
    assert [build_report(site["rows"])["summary"]["rejected_count"] for site in site_bundle["sites"]] == [1, 1]


def test_private_tmp_files_after_controlled_failure(tmp_path):
    unrelated = tmp_path / "do-not-delete.txt"
    unrelated.write_text("keep", encoding="utf-8")
    failed_path = None
    try:
        with tempfile.TemporaryDirectory(prefix="case-", dir=tmp_path) as directory:
            failed_path = Path(directory)
            (failed_path / "report.json").write_text('{"partial":', encoding="utf-8")
            raise RuntimeError("controlled failing operation")
    except RuntimeError:
        pass
    assert not failed_path.exists()
    with tempfile.TemporaryDirectory(prefix="case-", dir=tmp_path) as directory:
        target = Path(directory) / "report.json"
        assert not target.exists()
        atomic_write_json(target, {"worked_minutes": 60})
        assert target.read_text(encoding="utf-8").endswith("}\n")
    assert unrelated.read_text(encoding="utf-8") == "keep"


def test_concurrent_owned_directories_do_not_collide(tmp_path):
    def one(number):
        with tempfile.TemporaryDirectory(prefix="parallel-", dir=tmp_path) as directory:
            path = Path(directory) / "report.json"
            atomic_write_json(path, {"case": number})
            return str(path), path.read_text(encoding="utf-8")
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(one, [1, 2]))
    assert results[0][0] != results[1][0]
    assert '"case": 1' in results[0][1]
    assert '"case": 2' in results[1][1]
