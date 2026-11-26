from unittest import mock

from django.contrib.auth.models import Permission
from rest_framework import status
from rest_framework.test import APITestCase

from documents.models import Document
from documents.models import StoragePath
from paperless_testing.dirs import DirectoriesMixin
from paperless_testing.factories import UserFactory


class TestStoragePathCrossOwnerDeletion(DirectoriesMixin, APITestCase):
    def test_delete_owned_storage_path_queues_foreign_owned_documents(self) -> None:
        """
        A user who owns a storage path can delete it. Verify whether the
        deletion task is also queued for documents owned by another user.
        """
        attacker = UserFactory(username="storage_path_owner")
        victim = UserFactory(username="document_owner")
        storage_path = StoragePath.objects.create(
            name="attacker-owned-path",
            path="Documents/{title}",
            owner=attacker,
        )
        victim_document = Document.objects.create(
            mime_type="application/pdf",
            title="victim-private-document",
            owner=victim,
            storage_path=storage_path,
        )

        attacker.user_permissions.add(
            Permission.objects.get(
                codename="delete_storagepath",
                content_type__app_label="documents",
            ),
        )
        self.client.force_authenticate(user=attacker)

        with mock.patch(
            "documents.bulk_edit.bulk_update_documents.apply_async",
        ) as bulk_update_mock:
            response = self.client.delete(
                f"/api/storage_paths/{storage_path.pk}/",
            )

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        bulk_update_mock.assert_called_once()
        queued_ids = bulk_update_mock.call_args.kwargs["kwargs"]["document_ids"]
        self.assertIn(victim_document.pk, queued_ids)
