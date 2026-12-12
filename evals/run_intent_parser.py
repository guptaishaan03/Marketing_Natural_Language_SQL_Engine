#!/usr/bin/env python3
"""Phase 3, approach A5-parser: LLM (Groq gpt-oss-120b) question -> Intent IR,
then the C4 mechanical compiler Intent -> SQL, scored end-to-end.

Clean-room rules (the memorisation lesson):
- Few-shot examples in the prompt are 3 questions that are NOT in the golden
  set, written for this runner.
- The golden questions and their gold intents are never in the prompt.
- The parser sees the semantic layer (C1) — that is the system's contract,
  not the test answers.

Resume-safe: raw replies cache to evals/results/intent_llm_raw.jsonl.
Pacing 2.2s/call for the Groq free tier.
Outputs: evals/candidates_intent_llm.jsonl (for scorer.py) and a field-level
intent accuracy report printed at the end.
"""
import json
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from nl_to_sql.compiler import compile_intent  # noqa: E402

GROQ = Path.home() / "workspace/custom-connectors/custom.groq/bin/groq_chat.py"
MODEL = "openai/gpt-oss-120b"
CACHE = ROOT / "evals" / "results" / "intent_llm_raw.jsonl"


def _compact_sem() -> str:
    """Compact rendering of the semantic layer for the prompt.

    The full YAML is ~12k chars; the Groq free tier's tokens-per-minute
    limit rejects repeated full copies (429 after 2 calls, measured).
    This keeps every table, column, value domain and metric formula —
    the linking facts — and the short list of business rules that change
    answers. The full layer stays the contract for C3/C4 (local, free).
    """
    import yaml
    sem = yaml.safe_load((ROOT / "semantic_layer.yaml").read_text())
    lines = []
    for t, spec in sem["tables"].items():
        cols = []
        for c, cs in spec.get("columns", {}).items():
            vals = cs.get("values") or cs.get("values_measured")
            cols.append(f"{c}={vals}" if vals else c)
        lines.append(f"{t}: " + ", ".join(cols))
    for name, mspec in sem["metrics"].items():
        lines.append(f"metric {name}: {mspec.get('formula')}")
    lines.append(
        "RULES: funded is the money gateway (conversions/commissions/revenue "
        "exist only for funded leads). Lead statuses: submitted, approved, "
        "rejected, funded. Conversion rate = leads/clicks unless qualified. "
        "CPA = commissions / funded leads. Margin = revenue - commissions. "
        "Cost = SUM(commissions.amount). Views: v_affiliate_performance "
        "(per-affiliate total_leads, funded_leads, total_commission, "
        "total_revenue, cpa, margin); v_funnel_by_campaign (per-campaign "
        "clicks, leads, funded, click_to_lead_pct, lead_to_funded_pct). "
        "Fraud convention: fraud_score > 70 unless the question states a "
        "different threshold.")
    return "\n".join(lines)


SEM = _compact_sem()

FEWSHOT = [
    {"question": "How many campaigns are currently active?",
     "intent": {"entity": "campaigns", "measure": {"kind": "count", "field": "campaigns.campaign_id"},
                "filters": [{"field": "campaigns.status", "op": "=", "value": "active"}]}},
    {"question": "Average commission per affiliate in the legal vertical",
     "intent": {"entity": "commissions", "measure": {"kind": "avg", "field": "commissions.amount", "round": 2},
                "dimensions": [{"field": "affiliates.name"}],
                "filters": [{"field": "campaigns.vertical", "op": "=", "value": "legal"}],
                "order_by": [{"by": "measure", "direction": "desc"}]}},
    {"question": "Clicks per day over the last 14 days",
     "intent": {"entity": "clicks", "measure": {"kind": "count", "field": "clicks.click_id"},
                "dimensions": [{"field": "clicks.event_ts", "grain": "day"}],
                "time": {"field": "clicks.event_ts", "window": {"type": "relative_last_days", "days": 14, "anchor": "data_reference"}},
                "order_by": [{"by": "dimension", "direction": "asc"}]}},
]

SYSTEM = f"""You translate a question about a performance-marketing database into an Intent JSON object. You never write SQL.

The Intent form (version intent/1) has these fields:
- status: "answerable" | "ambiguous" | "unanswerable"
- entity: one of affiliates, campaigns, clicks, leads, conversions, commissions, revenue
- measure: {{"kind": "count"|"sum"|"avg"|"ratio"|"list"|"derived", "field": "table.column",
  "metric_ref": a metric name below when the question names one,
  "numerator"/"denominator": {{"kind":"count","field":"table.column","filters":[...]}} for ratio,
  "round": 2 for percentages and money averages}}
- dimensions: [{{"field": "table.column", "grain": "day"|"month" (only for time columns)}}]
- filters: [{{"field": "table.column", "op": "="|"!="|">"|">="|"<"|"<="|"in"|"is_null", "value": ...}}]
- time: {{"field": the event-time column, "window": {{"type": "relative_last_days", "days": N, "anchor": "data_reference"}}}} or null
- having: [{{"field": "table.column", "measure_kind": "avg", "op": ">", "value_ref": "global_avg(leads.fraud_score)"}}] for above/below-average questions
- order_by: [{{"by": "measure"|"dimension", "direction": "desc"|"asc"}}]
- limit: integer or null
- ambiguity: [{{"term": ..., "readings": [...], "chosen": ..., "needs_clarification": false, "basis": "project_definition"|"explicit_in_question"}}]
- preferred_source: "v_affiliate_performance" or "v_funnel_by_campaign" ONLY when the question asks exactly what that view precomputes, else null

Rules:
- Field refs are always table.column from the semantic layer below. Never invent a column.
- Money for a funded lead: conversions.amount is the conversion amount; commissions.amount is what the affiliate earned; revenue.amount is what the business received.
- A ratio question ("rate", "percentage") must use kind "ratio" with explicit numerator and denominator, and set metric_ref when a named metric matches.
- "Conversion rate" without qualification = the project definition: leads/clicks (metric_ref click_to_lead_pct). Record the ambiguity entry.
- Relative time ("last 7 days") always uses anchor "data_reference" and the entity's event-time column (clicks.event_ts for clicks, leads.created_at for leads/conversions/commissions/revenue by their lead).
- If a threshold is stated in the question ("above 80"), use it exactly, even if a convention differs; record an ambiguity entry noting the override.
- DISPLAY COLUMNS: when grouping by, listing, or ranking an entity, use its display column — affiliates.name, campaigns.brand_name — never its *_id column, unless the question explicitly asks for IDs. "Each campaign" means brand_name; "each affiliate" means name.
- ROUNDING: percentages, money and fraud-score averages round to 2. Averages of time_on_page_sec round to 1.
- ORDER BY FIELD (IR v1.1): superlative time questions — "most recently joined", "latest", "earliest", "oldest", "newest campaign" — order by the relevant DATE field, using order_by entry {{"by": "field", "field": "table.date_column", "direction": "desc" for most recent / "asc" for earliest}}, never by the listed name column.
- MULTI-FIELD LISTS (IR v1.2): when the question asks for an entity "with their X" or names two things to show ("leads with their status", "name and country"), set measure.fields to ALL columns to display, primary first, e.g. ["leads.lead_id", "leads.status"]. Otherwise leave fields unset.
- DISTINCT COUNTS (IR v1.3): "how many distinct/unique/different X" -> measure {{"kind": "count", "field": "<the X column>", "distinct": true}}.
- RANKING ONLY (IR v1.3): when the question asks WHICH entity ranks first and to show only it ("which affiliate has the most funded leads? show just the name"), set "ranking_only": true on the measure so the count itself is not returned as a column.
- AMBIGUITY DISCIPLINE (v1.3): status "ambiguous" ONLY when two readings would produce genuinely different SQL AND both are plausible for this schema. A question naming a clear metric and a clear filter is answerable even if a pedant could invent alternatives — do NOT mark it ambiguous. When you do mark ambiguous, readings must name the concrete alternatives.
- VALUE DISCIPLINE (v1.3): filter values must be copied EXACTLY from the semantic layer's value lists (e.g. traffic_source is one of affiliate/owned/paid_media). Never substitute a synonym or a marketing near-equivalent. If the question's phrase matches NO listed value, mark status ambiguous with the candidate values as readings instead of guessing.
- Output ONLY the JSON object. No explanation, no markdown fences.

SEMANTIC LAYER:
{SEM}

EXAMPLES (question -> intent):
{json.dumps(FEWSHOT, separators=(',', ':'))}
"""


CALL_TIMES_MS: list[int] = []


def latency_summary() -> str:
    """Gap-audit item (2026-12-10): the runners never timed the LLM
    calls. Every end-to-end number now ships with its serving cost."""
    if not CALL_TIMES_MS:
        return "no live calls this run (all cached)"
    ts = sorted(CALL_TIMES_MS)
    mean = sum(ts) / len(ts)
    p95 = ts[min(len(ts) - 1, int(0.95 * len(ts)))]
    return (f"{len(ts)} live calls, mean {mean/1000:.1f}s, "
            f"p95 {p95/1000:.1f}s, total {sum(ts)/1000:.0f}s")


def call_groq(question: str) -> str:
    prompt = SYSTEM + f"\nQUESTION: {question}\nINTENT JSON:"
    last = None
    for wait in (0, 30, 60, 120, 240, 240):
        if wait:
            time.sleep(wait)
        t0 = time.perf_counter()
        out = subprocess.run(
            ["python3", str(GROQ), "--model", MODEL, "--temperature", "0",
             "--prompt", prompt],
            capture_output=True, text=True, timeout=180)
        if out.returncode == 0:
            CALL_TIMES_MS.append(int((time.perf_counter() - t0) * 1000))
            return out.stdout.strip()
        last = out.stderr[-300:]
        if "429" not in out.stderr:
            break
    raise RuntimeError(last)


def extract_json(text: str) -> dict:
    text = re.sub(r"^```(json)?|```$", "", text.strip(), flags=re.M)
    start, end = text.find("{"), text.rfind("}")
    return json.loads(text[start:end + 1])


def normalise(raw: dict) -> dict:
    """Format repair only: fill defaults and coerce nulls the model emits
    for empty lists. No semantic choices are made or changed here."""
    it = {"version": "intent/1", "status": "answerable", "dimensions": [],
          "filters": [], "time": None, "having": [], "order_by": [],
          "limit": None, "ambiguity": [], "preferred_source": None,
          "unanswerable_reason": None}
    it.update(raw)
    for k in ("dimensions", "filters", "having", "order_by", "ambiguity"):
        if it.get(k) is None:
            it[k] = []
    for f in it.get("filters") or []:
        if f.get("op") == "in" and not isinstance(f.get("value"), list):
            f["value"] = [f.get("value")]  # scalar IN -> invalid SQL otherwise
    return it


def main() -> int:
    golden = [json.loads(l) for l in (ROOT / "evals" / "golden_v1.jsonl").read_text().splitlines() if l.strip()]
    gold_intents = {json.loads(l)["id"]: json.loads(l)
                    for l in (ROOT / "evals" / "intents_golden_v1.jsonl").read_text().splitlines() if l.strip()}
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    cache = {}
    if CACHE.exists():
        for l in CACHE.read_text().splitlines():
            if l.strip():
                d = json.loads(l)
                cache[d["id"]] = d["raw"]

    parsed, candidates = {}, []
    for g in golden:
        gid = g["id"]
        if gid not in cache:
            print(f"{gid}: calling Groq...", flush=True)
            cache[gid] = call_groq(g["question"])
            with open(CACHE, "a") as f:
                f.write(json.dumps({"id": gid, "raw": cache[gid]}) + "\n")
            time.sleep(2.2)
        try:
            it = normalise(extract_json(cache[gid]))
            it["id"] = gid
            parsed[gid] = it
        except Exception as e:
            print(f"{gid}: JSON parse failed: {e}")
            continue
        if it["status"] == "answerable":
            try:
                candidates.append({"id": gid, "sql": compile_intent(it)})
            except Exception as e:
                print(f"{gid}: compile failed: {e}")

    out = ROOT / "evals" / "candidates_intent_llm.jsonl"
    with open(out, "w") as f:
        for c in candidates:
            f.write(json.dumps(c) + "\n")
    parsed_path = ROOT / "evals" / "results" / "intents_llm_parsed.jsonl"
    with open(parsed_path, "w") as f:
        for gid, it in parsed.items():
            f.write(json.dumps(it) + "\n")

    # Field-level intent accuracy vs the hand-annotated gold intents.
    def filterset(it):
        return {(f["field"], f["op"], json.dumps(f.get("value"))) for f in it.get("filters", [])}
    fields = {"entity": 0, "measure_kind": 0, "measure_field_or_metric": 0,
              "dimensions": 0, "filters": 0, "time": 0, "limit": 0}
    n = 0
    for gid, gold in gold_intents.items():
        p = parsed.get(gid)
        if not p:
            continue
        n += 1
        fields["entity"] += p.get("entity") == gold["entity"]
        pm, gm = p.get("measure", {}), gold["measure"]
        fields["measure_kind"] += pm.get("kind") == gm["kind"]
        fields["measure_field_or_metric"] += bool(
            pm.get("field") == gm.get("field") or
            (pm.get("metric_ref") and pm.get("metric_ref") == gm.get("metric_ref")))
        fields["dimensions"] += ({d["field"] for d in p.get("dimensions", [])}
                                 == {d["field"] for d in gold["dimensions"]})
        fields["filters"] += filterset(p) == filterset(gold)
        fields["time"] += (p.get("time") is None) == (gold.get("time") is None) and (
            p.get("time") is None or
            p["time"].get("window", {}).get("days") == (gold["time"].get("window") or {}).get("days"))
        fields["limit"] += p.get("limit") == gold.get("limit")
    print(f"\nparsed {n}/{len(golden)} intents; compiled {len(candidates)}")
    print(f"parser latency: {latency_summary()}")
    print("field-level intent accuracy (vs hand-annotated gold intents):")
    for k, v in fields.items():
        print(f"  {k:26s} {v}/{n}  {100*v/n:.1f}%")
    return 0


if __name__ == "__main__":
    sys.exit(main())
