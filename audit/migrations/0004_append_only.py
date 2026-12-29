from django.db import migrations

# The database itself refuses to change or delete entries, even if our code has
# a mistake. Whoever owns the database could still remove this protection.

SQLITE = [
    f"""CREATE TRIGGER audit_no_{action} BEFORE {action} ON audit_auditlog
        BEGIN SELECT RAISE(ABORT, 'Audit entries are permanent'); END"""
    for action in ('update', 'delete')
]
POSTGRESQL = [
    """CREATE FUNCTION audit_is_permanent() RETURNS trigger LANGUAGE plpgsql AS $$
       BEGIN RAISE EXCEPTION 'Audit entries are permanent'; END $$""",
    """CREATE TRIGGER audit_permanent BEFORE UPDATE OR DELETE ON audit_auditlog
       FOR EACH ROW EXECUTE FUNCTION audit_is_permanent()""",
]


def protect(apps, schema_editor):
    vendor = schema_editor.connection.vendor
    for sql in {'sqlite': SQLITE, 'postgresql': POSTGRESQL}.get(vendor, []):
        schema_editor.execute(sql)


def unprotect(apps, schema_editor):
    vendor = schema_editor.connection.vendor
    if vendor == 'sqlite':
        schema_editor.execute('DROP TRIGGER audit_no_update')
        schema_editor.execute('DROP TRIGGER audit_no_delete')
    elif vendor == 'postgresql':
        schema_editor.execute('DROP TRIGGER audit_permanent ON audit_auditlog')
        schema_editor.execute('DROP FUNCTION audit_is_permanent()')


class Migration(migrations.Migration):
    dependencies = [('audit', '0003_alter_auditlog_action')]
    operations = [migrations.RunPython(protect, unprotect)]
