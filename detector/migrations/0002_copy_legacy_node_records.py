import json
from datetime import datetime, timezone
from django.db import migrations

def copy_legacy(apps, schema_editor):
    connection = schema_editor.connection
    tables = set(connection.introspection.table_names())
    if "analyses" not in tables:
        return
    Analysis = apps.get_model("detector", "Analysis")
    ActivityLog = apps.get_model("detector", "ActivityLog")
    quote = connection.ops.quote_name
    with connection.cursor() as cursor:
        cursor.execute(f"SELECT * FROM {quote('analyses')} ORDER BY id")
        names = [col[0] for col in cursor.description]
        rows = [dict(zip(names, row)) for row in cursor.fetchall()]
    existing = set(Analysis.objects.values_list("id", flat=True))
    for row in rows:
        if row["id"] in existing:
            continue
        raw_signals = row.get("signals") or "[]"
        try:
            signals = json.loads(raw_signals) if isinstance(raw_signals, str) else raw_signals
        except (TypeError, json.JSONDecodeError):
            signals = []
        created = row.get("created_at")
        try:
            created = datetime.fromisoformat(str(created).replace("Z", "+00:00"))
            if created.tzinfo is None:
                created = created.replace(tzinfo=timezone.utc)
        except (ValueError, TypeError):
            created = datetime.now(timezone.utc)
        Analysis.objects.create(
            id=row["id"], filename=str(row.get("filename") or "")[:200],
            verdict=row.get("verdict") or "uncertain", ai_probability=int(row.get("ai_probability") or 0),
            confidence=int(row.get("confidence") or 0), width=int(row.get("width") or 0),
            height=int(row.get("height") or 0), file_size=int(row.get("file_size") or 0),
            signals=signals if isinstance(signals, list) else [], method=row.get("method") or "heuristic",
            created_at=created,
        )
    if "activity_logs" in tables:
        with connection.cursor() as cursor:
            cursor.execute(f"SELECT * FROM {quote('activity_logs')} ORDER BY id")
            names = [col[0] for col in cursor.description]
            logs = [dict(zip(names, row)) for row in cursor.fetchall()]
        existing_logs = set(ActivityLog.objects.values_list("id", flat=True))
        for row in logs:
            if row["id"] in existing_logs:
                continue
            raw = row.get("details") or "{}"
            try:
                details = json.loads(raw) if isinstance(raw, str) else raw
            except (TypeError, json.JSONDecodeError):
                details = {}
            created = row.get("created_at")
            try:
                created = datetime.fromisoformat(str(created).replace("Z", "+00:00"))
                if created.tzinfo is None:
                    created = created.replace(tzinfo=timezone.utc)
            except (ValueError, TypeError):
                created = datetime.now(timezone.utc)
            ActivityLog.objects.create(
                id=row["id"], action=row.get("action") or "legacy", details=details if isinstance(details, dict) else {},
                ip_address=row.get("ip_address") or "", user_agent=row.get("user_agent") or "", created_at=created,
            )
    if connection.vendor == "postgresql":
        for table in ("detector_analysis", "detector_activitylog"):
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_get_serial_sequence(%s, 'id')", [table])
                sequence = cursor.fetchone()[0]
                if sequence:
                    cursor.execute("SELECT setval(%s, COALESCE((SELECT MAX(id) FROM " + quote(table) + "), 1), EXISTS(SELECT 1 FROM " + quote(table) + "))", [sequence])

class Migration(migrations.Migration):
    dependencies = [("detector", "0001_initial")]
    operations = [migrations.RunPython(copy_legacy, migrations.RunPython.noop)]
