from datetime import datetime, timezone
from django.db import migrations

def _parse(value):
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    except (ValueError, TypeError):
        return None

def restore_created_at(apps, schema_editor):
    connection = schema_editor.connection
    tables = set(connection.introspection.table_names())
    quote = connection.ops.quote_name
    for old_table, model_name in (("analyses", "Analysis"), ("activity_logs", "ActivityLog")):
        if old_table not in tables:
            continue
        with connection.cursor() as cursor:
            cursor.execute(f"SELECT id, created_at FROM {quote(old_table)}")
            timestamps = cursor.fetchall()
        Model = apps.get_model("detector", model_name)
        for pk, value in timestamps:
            created = _parse(value)
            if created is not None:
                Model.objects.filter(pk=pk).update(created_at=created)

class Migration(migrations.Migration):
    dependencies = [("detector", "0002_copy_legacy_node_records")]
    operations = [migrations.RunPython(restore_created_at, migrations.RunPython.noop)]
