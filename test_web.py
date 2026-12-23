"""End-to-end tests for the FastAPI web backend."""
import io
import unittest
import zipfile

from fastapi.testclient import TestClient

from web_app import app


class WebAppTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_index_and_info_and_demo(self):
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("Protein Alignment Studio", resp.text)

        info = self.client.get("/api/info")
        self.assertEqual(info.status_code, 200)
        data = info.json()
        self.assertIn("biopython", data)
        self.assertTrue(data["has_demo"])

        demo = self.client.get("/api/demo")
        self.assertEqual(demo.status_code, 200)
        self.assertIn(">Demo_A", demo.json()["text_a"])

    def test_align_demo_and_downloads(self):
        demo = self.client.get("/api/demo").json()
        resp = self.client.post(
            "/api/align",
            data={
                "text_a": demo["text_a"],
                "text_b": demo["text_b"],
                "sites": "8, 16, 28",
                "shuffle": "29",
                "seed": "103",
                "note": "测试网页端中文报告导出",
                "auto_font": "true",
            },
        )
        self.assertEqual(resp.status_code, 200, resp.text)
        body = resp.json()
        job_id = body["job_id"]
        self.assertIn("Biopython global", body["meta"]["stats"])
        self.assertEqual(body["meta"]["stats"]["Biopython global"]["gaps"], 1)
        self.assertEqual(body["meta"]["permutation"]["repeats"], 29)
        self.assertIsNotNone(body["histogram"])
        self.assertIn("report.pdf", body["files"])
        self.assertIn("global.aln", body["files"])
        self.assertIn("results.json", body["files"])

        pdf_resp = self.client.get(f"/api/jobs/{job_id}/files/report.pdf?inline=1")
        self.assertEqual(pdf_resp.status_code, 200)
        self.assertTrue(pdf_resp.content.startswith(b"%PDF"))

        zip_resp = self.client.get(f"/api/jobs/{job_id}/bundle.zip")
        self.assertEqual(zip_resp.status_code, 200)
        with zipfile.ZipFile(io.BytesIO(zip_resp.content)) as zf:
            names = set(zf.namelist())
            self.assertTrue({"report.pdf", "global.aln", "results.json"}.issubset(names))

    def test_reject_invalid_input(self):
        resp = self.client.post(
            "/api/align",
            data={"text_a": ">a\nACGTACGT", "text_b": ">b\nMPELRD", "shuffle": "0"},
        )
        self.assertEqual(resp.status_code, 400)

        resp_bad_file = self.client.get("/api/jobs/000000000000/files/../../etc/passwd")
        self.assertEqual(resp_bad_file.status_code, 404)
