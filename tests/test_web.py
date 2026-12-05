"""Web console: API end to end on the practice set and on uploads, plus upload safety."""
from __future__ import annotations

import io
import time
import zipfile

import pytest

fastapi = pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from depulse_web import analysis, jobs  # noqa: E402
from depulse_web.app import create_app  # noqa: E402

SECRET = "web-test-secret"


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(jobs, "RUNS", tmp_path / "runs")
    return TestClient(create_app(jobs.JobStore(), allowed_hosts=("testserver",)))


def wait(c: TestClient, job_id: str, timeout: float = 300) -> dict:
    end = time.time() + timeout
    while time.time() < end:
        j = c.get(f"/api/runs/{job_id}").json()
        if j["status"] in ("done", "failed"):
            return j
        time.sleep(0.2)
    raise AssertionError("run did not finish")


def test_static_shell_and_headers(client):
    r = client.get("/")
    assert r.status_code == 200 and "app.js" in r.text
    assert "default-src 'self'" in r.headers["content-security-policy"]
    assert client.get("/static/app.js").status_code == 200


@pytest.mark.skipif(not jobs.PRACTICE_INPUT.is_dir(), reason="practice data not in this checkout")
def test_practice_run_end_to_end(client):
    r = client.post("/api/runs", data={"secret": SECRET, "source": "practice"})
    assert r.status_code == 200, r.text
    job = wait(client, r.json()["id"])
    assert job["status"] == "done", job["error"]
    s = job["summary"]
    assert s["paired"] is True
    assert s["counts"]["files_total"] == 200
    assert s["counts"]["files_sanitized"] + s["counts"]["files_quarantined"] == 200
    ev = job["evaluation"]
    assert ev["check"]["ok"] and ev["check"]["pii_leaked"] == 0 and ev["check"]["canaries_found"] == 0
    assert ev["attack"]["ok"] and 0 <= ev["attack"]["overall_risk"] < 0.2

    files = client.get(f"/api/runs/{job['id']}/files").json()
    assert len(files) == 200
    released = next(f for f in files if f["status"] == "sanitized" and f["folder"] == "discharge")
    d = client.get(f"/api/runs/{job['id']}/files/{released['i']}").json()
    assert d["diff"]["highlighted"] and d["diff"]["changes"] > 0
    assert any(op == "del" for op, _ in d["diff"]["left"])
    held = next(f for f in files if f["status"] == "quarantined")
    assert client.get(f"/api/runs/{job['id']}/sanitized/{held['i']}").status_code == 404

    pts = client.get(f"/api/runs/{job['id']}/patients").json()
    assert len(pts["patients"]) == s["patients"]
    assert all(p["pseudonym"].startswith("PSN-") for p in pts["patients"])

    z = client.get(f"/api/runs/{job['id']}/download")
    names = zipfile.ZipFile(io.BytesIO(z.content)).namelist()
    assert "report.json" in names and "records.jsonl" in names
    assert all(n.startswith("sanitized/") for n in names if n not in ("report.json", "records.jsonl"))
    assert client.get(f"/api/runs/{job['id']}/files/9999").status_code == 404


def test_upload_folder_run(client):
    note = ("Patient Name: Ramesh Kumar Verma\nMobile: 9876543210\nAge: 54 Yrs\n"
            "Diagnosis: Type 2 diabetes mellitus. HbA1c 8.2%.\n").encode()
    csv = b"patient_name,phone,age,diagnosis\nSunita Devi,9123456780,41,Hypertension\n"
    files = [("files", ("a.txt", note, "text/plain")), ("files", ("b.csv", csv, "text/csv"))]
    r = client.post("/api/runs", data={"secret": SECRET, "source": "upload", "paths": ["export/notes/a.txt", "export/b.csv"]},
                    files=files)
    assert r.status_code == 200, r.text
    job = wait(client, r.json()["id"])
    assert job["status"] == "done", job["error"]
    listed = client.get(f"/api/runs/{job['id']}/files").json()
    assert [f["input"] for f in listed] == ["b.csv", "notes/a.txt"]     # shared root folder dropped
    assert job["evaluation"] is None                                      # no answer key for uploads
    out = (jobs.RUNS / job["id"] / "output" / "sanitized")
    text = "".join(p.read_text(encoding="utf-8") for p in out.rglob("*") if p.is_file())
    for pii in ("Ramesh", "9876543210", "Sunita", "9123456780"):
        assert pii not in text
    assert "HbA1c 8.2%" in text and "Hypertension" in text
    assert client.delete(f"/api/runs/{job['id']}").status_code == 200
    assert not (jobs.RUNS / job["id"]).exists()
    assert client.get(f"/api/runs/{job['id']}").status_code == 404


def test_zip_with_unsafe_entry_is_refused(client):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("ok/note.txt", "Patient: Asha Rani\n")
        zf.writestr("../escape.txt", "x")
    r = client.post("/api/runs", data={"secret": SECRET, "source": "upload"},
                    files=[("files", ("batch.zip", buf.getvalue(), "application/zip"))])
    assert r.status_code == 400 and "refused path" in r.json()["detail"]
    assert not (jobs.RUNS.parent / "escape.txt").exists()


@pytest.mark.parametrize("bad", ["../x.txt", "/etc/passwd", "C:/x.txt", "a/../../x", "a/./b"])
def test_unsafe_paths_refused(bad):
    with pytest.raises(jobs.UploadError):
        jobs.safe_rel(bad)


def test_input_validation(client):
    assert client.post("/api/runs", data={"secret": "short", "source": "practice"}).status_code == 400
    assert client.post("/api/runs", data={"secret": SECRET, "source": "nope"}).status_code == 400
    assert client.post("/api/runs", data={"secret": SECRET, "source": "upload"}).status_code == 400
    assert client.get("/api/runs/not-an-id").status_code == 404
    assert client.get("/api/runs/../../etc").status_code == 404


def test_secret_never_written(client):
    r = client.post("/api/runs", data={"secret": "unique-secret-7f3a9", "source": "upload"},
                    files=[("files", ("n.txt", b"Name: Kamla Devi\n", "text/plain"))])
    job = wait(client, r.json()["id"])
    assert job["status"] == "done"
    for p in (jobs.RUNS / job["id"]).rglob("*"):
        if p.is_file():
            assert b"unique-secret-7f3a9" not in p.read_bytes(), p


def test_diff_segments_roundtrip():
    a, b = "Name: Ravi Shankar, Age 40", "Name: PSN-ABCDEFGH, Age 30-49"
    d = analysis.diff_segments(a, b)
    assert "".join(t for _, t in d["left"]) == a
    assert "".join(t for _, t in d["right"]) == b
    assert d["changes"] >= 2


DEMO = jobs.ROOT / "samples" / "upload_demo"


def _demo_upload(c: TestClient, secret: str) -> dict:
    files, paths = [], []
    for p in sorted(DEMO.rglob("*")):
        if p.is_file():
            files.append(("files", (p.name, p.read_bytes(), "application/octet-stream")))
            paths.append("upload_demo/" + p.relative_to(DEMO).as_posix())
    r = c.post("/api/runs", data={"secret": secret, "source": "upload", "paths": paths}, files=files)
    assert r.status_code == 200, r.text
    job = wait(c, r.json()["id"])
    assert job["status"] == "done", job["error"]
    return job


def _groups(c: TestClient, job_id: str) -> dict:
    pts = c.get(f"/api/runs/{job_id}/patients").json()["patients"]
    return {p["pseudonym"]: sorted(r["file"] + "#" + r["loc"] for r in p["records"]) for p in pts}


@pytest.mark.skipif(not DEMO.is_dir(), reason="samples/upload_demo not in this checkout")
def test_demo_set_links_one_patient_across_files(client):
    job = _demo_upload(client, SECRET)
    assert job["summary"]["counts"]["files_quarantined"] == 1          # the PDF placeholder
    groups = _groups(client, job["id"])
    biggest = max(groups.values(), key=len)
    # the invented patient appears in the CSV, the discharge note, the Hindi note and the lab JSON
    assert {g.split("#")[0].rsplit("/", 1)[-1] for g in biggest} == {
        "opd_visits.csv", "discharge_meena.txt", "nursing_note_hi.txt", "lab_results.json"}


@pytest.mark.skipif(not DEMO.is_dir(), reason="samples/upload_demo not in this checkout")
def test_same_secret_same_pseudonyms_across_runs(client):
    a = _groups(client, _demo_upload(client, SECRET)["id"])
    b = _groups(client, _demo_upload(client, SECRET)["id"])
    c = _groups(client, _demo_upload(client, "a-different-secret")["id"])
    assert a == b                                   # an identical batch with the same key: identical codes
    assert not set(a) & set(c)                      # a new secret gives all-new pseudonyms
    assert sorted(map(len, a.values())) == sorted(map(len, c.values()))   # same grouping


# ---------------------------------------------------------------- security

def test_dns_rebinding_host_refused(client):
    assert client.get("/api/info", headers={"host": "evil.example"}).status_code == 400
    assert client.get("/api/info").status_code == 200


def test_tunnel_host_needs_token_and_keeps_origin_check():
    tun = "abc-def.trycloudflare.com"
    c = TestClient(create_app(jobs.JobStore(), token="t0ken-xyz", allowed_hosts=("testserver", tun)),
                   base_url=f"https://{tun}")
    assert c.get("/api/info").status_code == 401                         # tunnel host, no token
    assert c.get("/?token=wrong", follow_redirects=False).status_code != 303
    assert c.get("/?token=t0ken-xyz", follow_redirects=False).status_code == 303
    assert c.get("/api/info").status_code == 200
    form = {"secret": SECRET, "source": "practice"}
    assert c.post("/api/runs", data=form, headers={"origin": "https://evil.trycloudflare.com"}).status_code == 403
    assert c.get("/api/info", headers={"host": "other.trycloudflare.com"}).status_code == 400


def test_cross_site_writes_refused(client):
    form = {"secret": SECRET, "source": "practice"}
    assert client.post("/api/runs", data=form, headers={"origin": "http://evil.example"}).status_code == 403
    assert client.post("/api/runs", data=form, headers={"sec-fetch-site": "cross-site"}).status_code == 403
    assert client.delete("/api/runs/0123456789ab", headers={"origin": "http://evil.example"}).status_code == 403
    assert client.get("/api/runs").status_code == 200


def test_security_headers(client):
    r = client.get("/")
    for k in ("content-security-policy", "x-frame-options", "cross-origin-opener-policy",
              "cross-origin-resource-policy", "permissions-policy", "referrer-policy"):
        assert k in r.headers, k


def test_access_token_flow(tmp_path, monkeypatch):
    monkeypatch.setattr(jobs, "RUNS", tmp_path / "runs")
    c = TestClient(create_app(jobs.JobStore(), token="t0ken-abc", allowed_hosts=("testserver",)),
                   follow_redirects=False)
    assert c.get("/").status_code == 200                      # the page shell holds no data
    assert c.get("/api/runs").status_code == 401              # the API is locked
    assert c.get("/?token=wrong").status_code == 401
    r = c.get("/?token=t0ken-abc")
    assert r.status_code == 303 and r.headers["location"] == "/"
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    assert c.get("/api/runs").status_code == 200              # the cookie now unlocks the API
    c.cookies.clear()
    c.cookies.set("depulse_session", "guess")
    assert c.get("/api/runs").status_code == 401


def test_delete_originals_keeps_results(client):
    r = client.post("/api/runs", data={"secret": SECRET, "source": "upload"},
                    files=[("files", ("n.txt", b"Patient Name: Kamla Devi\nBP 120/80\n", "text/plain"))])
    job = wait(client, r.json()["id"])
    assert client.delete(f"/api/runs/{job['id']}/originals").status_code == 200
    assert not (jobs.RUNS / job["id"] / "input").exists()
    assert client.get(f"/api/runs/{job['id']}").json()["originals_deleted"] is True
    files = client.get(f"/api/runs/{job['id']}/files").json()
    assert files[0]["status"] == "sanitized"
    d = client.get(f"/api/runs/{job['id']}/files/0").json()
    assert d["original_note"] == "deleted after the run"
    assert "BP 120/80" in "".join(t for _, t in d["diff"]["right"])
    assert client.get(f"/api/runs/{job['id']}/download").status_code == 200


def test_delete_originals_drops_original_file_names(client):
    files = [("files", ("Discharge_Summary_Kamla_Devi_UHID-0101.txt", b"Patient Name: Kamla Devi\nUHID: UHID-0101\n", "text/plain")),
             ("files", ("Kamla_Devi_scan.pdf", b"%PDF-1.4\n", "application/pdf"))]
    r = client.post("/api/runs", data={"secret": SECRET, "source": "upload"}, files=files)
    job = wait(client, r.json()["id"])
    assert client.delete(f"/api/runs/{job['id']}/originals").status_code == 200
    listed = [f["input"] for f in client.get(f"/api/runs/{job['id']}/files").json()]
    assert not any("Kamla" in n or "0101" in n for n in listed), listed
    on_disk = "".join(p.read_text(encoding="utf-8", errors="ignore") for p in (jobs.RUNS / job["id"]).glob("*.json"))
    assert "Kamla" not in on_disk


@pytest.mark.skipif(not jobs.PRACTICE_INPUT.is_dir(), reason="practice data not in this checkout")
def test_practice_originals_cannot_be_deleted(client):
    r = client.post("/api/runs", data={"secret": SECRET, "source": "practice"})
    j = wait(client, r.json()["id"])
    assert client.delete(f"/api/runs/{j['id']}/originals").status_code == 400
    assert jobs.PRACTICE_INPUT.is_dir()
