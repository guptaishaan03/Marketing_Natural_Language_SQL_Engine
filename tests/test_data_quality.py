"""C7 data-quality scanner: clean on the seeded DB, and proven against
planted corruption — a checker that has never caught anything is a
checker that has never been tested."""
import shutil
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from nl_to_sql.data_quality import scan  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "affiliati.db"


def _dirty_copy(tmp_path):
    dst = tmp_path / "dirty.db"
    shutil.copy(DB, dst)
    con = sqlite3.connect(dst)
    # dangling FK: a lead pointing at a click that does not exist
    con.execute("INSERT INTO leads (lead_id, click_id, campaign_id,"
                " affiliate_id, status, created_at) VALUES"
                " (900001, 999999, 1, 1, 'funded', '2026-01-01')")
    # domain violation: a vertical the layer does not declare
    con.execute("INSERT INTO campaigns (campaign_id, brand_name, vertical,"
                " pricing_model, status, start_date) VALUES"
                " (900001, 'Bad U', 'education', 'CPA', 'active', '2026-01-01')")
    # name variant: normalises to the same name as Affiliate_1
    con.execute("INSERT INTO affiliates (affiliate_id, name, vertical_focus,"
                " status, join_date) VALUES"
                " (900001, 'affiliate 1', 'legal', 'active', '2026-01-01')")
    con.commit()
    con.close()
    return dst


def test_seeded_db_scans_clean():
    r = scan(DB)
    assert r["clean"], r["findings"]
    assert r["tables"] == 7


def test_planted_corruption_is_caught(tmp_path):
    r = scan(_dirty_copy(tmp_path))
    kinds = {(f["check"], f.get("table")) for f in r["findings"]}
    assert ("dangling_fk", "leads") in kinds
    assert ("domain_violation", "campaigns") in kinds
    assert ("name_variant", "affiliates") in kinds
    assert not r["clean"]
