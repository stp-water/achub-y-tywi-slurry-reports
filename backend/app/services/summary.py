"""Counts for the admin summary page (decision E6). No maps."""
import csv
import io
from collections import Counter

from ..i18n import all_sign_codes, sign_label
from ..timeutil import uk_local


def build(reports, date_from, date_to) -> dict:
    events = {r.merge_group_id or r.id for r in reports}
    by_month_r, by_month_e = Counter(), {}
    for r in reports:
        m = uk_local(r.event_time).strftime("%Y-%m")
        by_month_r[m] += 1
        by_month_e.setdefault(m, set()).add(r.merge_group_id or r.id)
    sign_counts = Counter(c for r in reports for c in r.sign_codes)
    catch = Counter(r.operational_catchment or "Not identified" for r in reports)
    still = Counter(r.still_happening or "not_answered" for r in reports)
    return {
        "from": date_from.isoformat() if date_from else None,
        "to": date_to.isoformat() if date_to else None,
        "total_reports": len(reports),
        "total_events": len(events),
        "by_month": [{"month": m, "reports": by_month_r[m], "events": len(by_month_e[m])} for m in sorted(by_month_r)],
        "by_sign": [{"code": c, "label": sign_label(c), "reports": sign_counts[c]} for c in all_sign_codes() if sign_counts[c]],
        "by_catchment": [{"operational_catchment": k, "reports": v} for k, v in catch.most_common()],
        "by_still_happening": {k: still.get(k, 0) for k in ("yes", "no", "not_sure", "not_answered")},
        "closed_period_may_apply": sum(1 for r in reports if ((r.flags_json or {}).get("closed_period") or {}).get("may_apply")),
        "weather_available": sum(1 for r in reports if r.weather_status == "ok"),
    }


def to_csv(s: dict) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["section", "item", "reports", "events"])
    w.writerow(["total", "all", s["total_reports"], s["total_events"]])
    for m in s["by_month"]:
        w.writerow(["month", m["month"], m["reports"], m["events"]])
    for x in s["by_sign"]:
        w.writerow(["sign", f"{x['code']} {x['label']}", x["reports"], ""])
    for x in s["by_catchment"]:
        w.writerow(["operational_catchment", x["operational_catchment"], x["reports"], ""])
    for k, v in s["by_still_happening"].items():
        w.writerow(["still_happening", k, v, ""])
    w.writerow(["flag", "closed_period_may_apply", s["closed_period_may_apply"], ""])
    return buf.getvalue()
