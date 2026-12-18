"""Chinese UI text is an adapter over the identical machine report, not a second rule."""
from .report import build_report


def chinese_summary(rows):
    report = build_report(rows)
    summary = report["summary"]
    return {"report": report,
            "message": f"接受 {summary['accepted_count']} 条，拒绝 {summary['rejected_count']} 条，完成工时 {summary['worked_minutes']} 分钟。"}
