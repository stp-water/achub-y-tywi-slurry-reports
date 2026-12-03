"""Email to Achub y Tywi, one per report (decision 5).

Safety rule from the build prompt: test data must never reach a real inbox.
So, unless APP_ENV=production, email is only sent to a mail server on this
computer (a test mail catcher such as Mailpit on localhost:1025).
"""
import logging
import smtplib
from email.message import EmailMessage

from ..i18n import load, sign_label
from ..settings import Settings
from ..timeutil import uk_local
from .flags import describe_match

log = logging.getLogger("ayt")
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", "mailpit"}


class EmailSafetyError(RuntimeError):
    pass


def _fmt(dt) -> str:
    return uk_local(dt).strftime("%d %b %Y %H:%M") if dt else ""


def build_report_email(report, settings: Settings) -> EmailMessage:
    t = load("en")["email"]
    na = t["not_available"]
    lines = [t["intro"], ""]
    lines.append(f"{t['seen']}: {_fmt(report.event_time)} (UK time)")
    lines.append(f"{t['received']}: {_fmt(report.received_at)}")
    loc = f"{report.lat:.5f}, {report.lng:.5f} ({report.location_source}"
    loc += f", ±{report.accuracy_m:.0f} m)" if report.accuracy_m else ")"
    lines.append(f"{t['location']}: {loc}" + (f"  Grid ref {report.grid_ref}" if report.grid_ref else ""))
    lines.append(f"{t['map']}: https://www.openstreetmap.org/?mlat={report.lat:.5f}&mlon={report.lng:.5f}#map=16/{report.lat:.5f}/{report.lng:.5f}")
    if report.site_lat is not None:
        lines.append(f"Spreading site pin: {report.site_lat:.5f}, {report.site_lng:.5f}")
    place = ", ".join(x for x in (
        report.watercourse_name and f"{report.watercourse_name} ({report.watercourse_distance_m:.0f} m)",
        report.water_body_name and f"water body {report.water_body_name} {report.water_body_id or ''}".strip(),
        report.operational_catchment and f"{report.operational_catchment} catchment") if x)
    lines.append(f"{t['place']}: {place or na}")
    signs = "; ".join(f"{c} {sign_label(c)}" for c in report.sign_codes)
    lines.append(f"{t['signs']}: {signs or t['none']}")
    lines.append(f"{t['still']}: {report.still_happening or t['not_answered']}")
    w = report.weather_json if report.weather_status == "ok" else None
    lines.append(f"{t['rainfall']}: " + (f"{w['rainfall_mm']} mm in {w['window_hours']} h before, gauge {w['gauge_name']} ({w['distance_km']} km), NRW, unverified" if w else na))
    r = report.river_level_json if report.river_level_status == "ok" else None
    lines.append(f"{t['river']}: " + (f"{r['level_m']} m, {r['trend']}, station {r['station_name']} ({r['distance_km']} km), NRW, unverified" if r else na))
    cp = (report.flags_json or {}).get("closed_period") or {}
    if cp.get("may_apply"):
        lines.append(f"{t['flags']}: {cp['text']} " + "; ".join(describe_match(m) for m in cp["matches"]))
    lines.append(f"{t['photos']}: {len(report.photos)}")
    lines.append(f"{t['comments']}: {report.comments or t['none']}")
    lines += ["", f"{t['open_admin']}: {settings.admin_base_url}#report/{report.id}"]

    msg = EmailMessage()
    msg["Subject"] = t["subject"].format(reference=report.reference)
    msg["From"] = settings.smtp_from
    msg["To"] = settings.report_email_to
    msg.set_content("\n".join(lines))
    return msg


class SmtpSender:
    def __init__(self, settings: Settings):
        self.s = settings

    def send(self, msg: EmailMessage) -> None:
        if not self.s.smtp_host:
            raise EmailSafetyError("SMTP_HOST is not set; email not sent.")
        if self.s.app_env != "production" and self.s.smtp_host not in LOCAL_HOSTS:
            raise EmailSafetyError("Outside production, email may only go to a local test mail catcher.")
        with smtplib.SMTP(self.s.smtp_host, self.s.smtp_port, timeout=15) as smtp:
            if self.s.smtp_starttls:
                smtp.starttls()
            if self.s.smtp_user:
                smtp.login(self.s.smtp_user, self.s.smtp_password)
            smtp.send_message(msg)
