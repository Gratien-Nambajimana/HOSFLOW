from django.contrib.auth import get_user_model
from django.db import DatabaseError, transaction
from django.test import TestCase
from django.urls import reverse

from hospitals.models import Hospital

from .models import AuditLog
from .services import record


class AuditLogTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.superuser = get_user_model().objects.create_superuser('setup')
        cls.entry = record(
            cls.superuser, AuditLog.Action.UPDATED, Hospital, 7, ['name']
        )

    def test_entry_says_who_what_which_and_when(self):
        self.assertEqual(self.entry.user, self.superuser)
        self.assertEqual(self.entry.action, 'updated')
        self.assertEqual(self.entry.record_type, 'hospitals.hospital')
        self.assertEqual(self.entry.record_id, 7)
        self.assertEqual(self.entry.changed_fields, ['name'])
        self.assertIsNotNone(self.entry.created_at)

    def test_entry_cannot_be_changed_or_deleted(self):
        with self.assertRaises(TypeError):
            self.entry.save()
        with self.assertRaises(TypeError):
            self.entry.delete()

    def test_database_refuses_bulk_changes(self):
        entries = AuditLog.objects.filter(pk=self.entry.pk)
        with self.assertRaises(DatabaseError), transaction.atomic():
            entries.update(action='viewed')
        with self.assertRaises(DatabaseError), transaction.atomic():
            entries.delete()
        self.assertEqual(entries.get().action, 'updated')

    def test_admin_is_read_only(self):
        self.client.force_login(self.superuser)
        args = [self.entry.pk]
        self.assertEqual(
            self.client.get(reverse('admin:audit_auditlog_changelist')).status_code, 200
        )
        change = reverse('admin:audit_auditlog_change', args=args)
        self.assertEqual(self.client.get(change).status_code, 200)
        self.assertEqual(self.client.post(change, {}).status_code, 403)
        self.assertEqual(
            self.client.post(reverse('admin:audit_auditlog_delete', args=args)).status_code,
            403,
        )
        self.assertEqual(
            self.client.get(reverse('admin:audit_auditlog_add')).status_code, 403
        )
