import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from fastapi import HTTPException

from app.api.v1 import upload
from app.services.qdrant_service import QdrantService


class DocumentDeleteTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.workspace = Path(temporary.name)
        self.uploads = self.workspace / "uploads"
        self.uploads.mkdir()
        self.target = self.uploads / "Temporary audit.pdf"
        self.target.write_bytes(b"test PDF")
        self.keep = self.uploads / "comp.pdf"
        self.keep.write_bytes(b"unrelated PDF")

    async def test_removes_only_exact_pdf_and_its_index(self):
        with patch.object(upload, "UPLOAD_DIR", self.uploads), patch.object(QdrantService, "client") as client:
            response = await upload.delete_document(self.target.name)

        self.assertEqual(response.status_code, 204)
        self.assertFalse(self.target.exists())
        self.assertEqual(self.keep.read_bytes(), b"unrelated PDF")
        self.assertEqual(list(self.workspace.iterdir()), [self.uploads])
        client.delete.assert_called_once()
        params = client.delete.call_args.kwargs
        self.assertEqual(params["collection_name"], QdrantService.collection)
        self.assertIs(params["wait"], True)
        filters = params["points_selector"].filter.must
        self.assertEqual([(condition.key, condition.match.value) for condition in filters],
                         [("filename", self.target.name)])

    async def test_index_failure_restores_pdf_and_preserves_other_files(self):
        with (
            patch.object(upload, "UPLOAD_DIR", self.uploads),
            patch.object(QdrantService, "delete_document_chunks", side_effect=RuntimeError("offline")),
        ):
            with self.assertRaises(HTTPException) as caught:
                await upload.delete_document(self.target.name)

        self.assertEqual(caught.exception.status_code, 503)
        self.assertEqual(self.target.read_bytes(), b"test PDF")
        self.assertEqual(self.keep.read_bytes(), b"unrelated PDF")
        self.assertEqual(list(self.workspace.iterdir()), [self.uploads])

    async def test_unsafe_or_mismatched_filename_never_reaches_index(self):
        delete_chunks = Mock()
        with (
            patch.object(upload, "UPLOAD_DIR", self.uploads),
            patch.object(QdrantService, "delete_document_chunks", delete_chunks),
        ):
            for filename, expected in (("../comp.pdf", 400), ("..\\comp.pdf", 400),
                                       ("comp.pdf:alternate.pdf", 400), ("COMP.pdf", 404),
                                       ("missing.pdf", 404)):
                with self.subTest(filename=filename), self.assertRaises(HTTPException) as caught:
                    await upload.delete_document(filename)
                self.assertEqual(caught.exception.status_code, expected)
        delete_chunks.assert_not_called()
        self.assertTrue(self.keep.exists())
