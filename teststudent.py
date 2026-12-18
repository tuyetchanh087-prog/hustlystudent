"""
Bộ kiểm thử tự động cho Hustly Compass Backend.

Đặt file này cùng thư mục với studentobject.py (hoặc studentobject-v2.py).

Chạy trực tiếp:
    python test_studentobject.py
Hoặc với pytest:
    pytest test_studentobject.py -v

Lưu ý:
- Các test xác thực dùng file dữ liệu TẠM, không đụng vào hustly_users.json thật của bạn.
- Test API cần thư viện httpx:  pip install httpx
  (nếu chưa cài, các test đó sẽ tự động bị bỏ qua)
"""

import importlib.util
import json
import os
import tempfile
import time
import unittest
from pathlib import Path

# ---------------------------------------------------------------------------
# Nạp module backend (tự tìm đúng tên file)
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent
CANDIDATES = ["studentobject-v2.py", "studentobject.py"]


def _find_backend() -> Path:
    env = os.environ.get("HUSTLY_BACKEND")
    if env:
        return Path(env).resolve()
    for name in CANDIDATES:
        p = BASE_DIR / name
        if p.exists():
            return p
    raise FileNotFoundError(
        f"Không tìm thấy file backend. Hãy đặt test cạnh một trong các file: {CANDIDATES}"
    )


MODULE_PATH = _find_backend()
spec = importlib.util.spec_from_file_location("studentobject_backend", MODULE_PATH)
so = importlib.util.module_from_spec(spec)
spec.loader.exec_module(so)

try:
    from fastapi.testclient import TestClient

    HAS_CLIENT = True
except Exception:  # thiếu httpx hoặc fastapi
    HAS_CLIENT = False

_TMP_DIR = None
_REAL_USERS_FILE = so.USERS_FILE


def setUpModule():
    """Chuyển toàn bộ dữ liệu tài khoản sang thư mục tạm để test không ghi đè dữ liệu thật."""
    global _TMP_DIR
    _TMP_DIR = tempfile.TemporaryDirectory()
    so.USERS_FILE = Path(_TMP_DIR.name) / "test_users.json"
    _reset_auth_state()


def tearDownModule():
    so.USERS_FILE = _REAL_USERS_FILE
    _reset_auth_state()
    if _TMP_DIR:
        _TMP_DIR.cleanup()


def _reset_auth_state():
    so.users_db.clear()
    so.sessions.clear()
    so.failed_logins.clear()


def make_user(email="demo@test.com", name="Demo User", password="secret1") -> dict:
    """Tạo nhanh một người dùng (gọi thẳng hàm, không qua HTTP) và trả về bản ghi."""
    so.auth_register(so.RegisterRequest(name=name, email=email, password=password))
    return so.users_db[email.lower()]


# ===========================================================================
# 1. LOGIC AI: trích xuất thể lệ, kiểm tra điều kiện, gợi ý, kế hoạch
# ===========================================================================
class TestHustlyCompassAIWorkflow(unittest.TestCase):
    def setUp(self):
        _reset_auth_state()

    def test_extract_rules_with_evidence_and_warnings(self):
        sample = """Data Innovation Cup 2026
Hạn đăng ký: 20/05/2026
Đối tượng: sinh viên
Quy mô: 2-4 thành viên
Giải nhất: 20 triệu VNĐ
- Phân tích dữ liệu: 40%
- Python: 30%
- Sáng tạo đặc biệt: 20%
"""
        res = so.extract_rules(sample)
        self.assertEqual(res["name"]["value"], "Data Innovation Cup 2026")
        self.assertEqual(res["name"]["src"], 1)
        self.assertEqual(res["deadline"]["value"], "2026-05-20")
        self.assertEqual(res["team"]["value"], [2, 4])
        self.assertEqual(res["audience"]["value"], ["Uni"])
        self.assertEqual(res["rubric_weight_sum"], 90)
        self.assertIn("rubric", res)
        self.assertTrue(len(res["warnings"]) >= 2)  # tiêu chí không khớp + tổng != 100%

    def test_extract_rules_missing_fields(self):
        res = so.extract_rules("Chỉ có tên cuộc thi")
        self.assertIn("deadline", res["missing_fields"])
        self.assertIn("team", res["missing_fields"])
        self.assertIn("rubric", res["missing_fields"])

    def test_eligibility_validation_expired(self):
        expired = next(c for c in so.INITIAL_COMPETITIONS if c["id"] == 8)
        profile = so.Profile(**so.PRESETS["Growth"])
        passed, checks = so.validate_eligibility(expired, profile)
        self.assertFalse(passed)
        deadline_check = next(c for c in checks if c["code"] == "deadline")
        self.assertFalse(deadline_check["ok"])

    def test_eligibility_validation_solo_vs_team(self):
        team_comp = next(c for c in so.INITIAL_COMPETITIONS if c["id"] == 1)
        solo_profile = so.Profile(**{**so.PRESETS["Growth"], "team": "solo"})
        passed, checks = so.validate_eligibility(team_comp, solo_profile)
        self.assertFalse(passed)
        team_check = next(c for c in checks if c["code"] == "team_size")
        self.assertFalse(team_check["ok"])

    def test_recommendation_engine_breakdown_and_explanation(self):
        comp = next(c for c in so.INITIAL_COMPETITIONS if c["id"] == 3)
        profile = so.Profile(**so.PRESETS["Growth"])
        ev = so.evaluate_competition(comp, profile)
        self.assertIn("score_breakdown", ev)
        self.assertIn("formula", ev["score_breakdown"])
        self.assertTrue(len(ev["why"]) >= 2)
        self.assertTrue(len(ev["gaps"]) == len(comp["r"]))
        for g in ev["gaps"]:
            if g["gap"] > 0:
                self.assertIsNotNone(g["exercise"])

    def test_missing_stats_not_disclosed(self):
        no_stats = next(c for c in so.INITIAL_COMPETITIONS if c["id"] == 6)
        st = so.format_competition_stats(no_stats)
        self.assertFalse(st["has_data"])
        self.assertIsNone(st["latest"])

    def test_all_presets_produce_valid_scores(self):
        for name, preset in so.PRESETS.items():
            profile = so.Profile(**preset)
            for comp in so.INITIAL_COMPETITIONS:
                ev = so.evaluate_competition(comp, profile)
                with self.subTest(preset=name, competition=comp["id"]):
                    self.assertIn("score_breakdown", ev)

    def test_api_routes_with_logged_in_user(self):
        """Gọi thẳng các hàm route, truyền bản ghi người dùng thay cho token."""
        user = make_user()
        info = so.api_info()
        self.assertEqual(info["version"], "2.2.0")

        matches = so.get_matches(user=user)
        self.assertIn("portfolio", matches)
        self.assertIn("ineligible", matches)

        plan = so.get_plan(3, user=user)
        self.assertEqual(len(plan["phases"]), 4)
        self.assertTrue(len(plan["checklist"]) >= 4)
        self.assertTrue(len(plan["teammate_suggestions"]) <= 3)
        for tm in plan["teammate_suggestions"]:
            self.assertIn("covers_gaps", tm)


# ===========================================================================
# 2. BĂM MẬT KHẨU
# ===========================================================================
class TestPasswordHashing(unittest.TestCase):
    def test_hash_is_salted_and_verifiable(self):
        salt1, h1 = so._hash_password("matkhau123")
        salt2, h2 = so._hash_password("matkhau123")
        self.assertNotEqual(salt1, salt2)  # mỗi lần salt khác nhau
        self.assertNotEqual(h1, h2)
        self.assertNotIn("matkhau123", h1)
        self.assertTrue(so._verify_password("matkhau123", salt1, h1))
        self.assertTrue(so._verify_password("matkhau123", salt2, h2))

    def test_wrong_password_rejected(self):
        salt, h = so._hash_password("matkhau123")
        self.assertFalse(so._verify_password("matkhau124", salt, h))
        self.assertFalse(so._verify_password("", salt, h))


# ===========================================================================
# 3. API XÁC THỰC (đăng ký / đăng nhập / phiên / phân quyền)
# ===========================================================================
@unittest.skipUnless(HAS_CLIENT, "Cần cài httpx để chạy test API:  pip install httpx")
class TestAuthAPI(unittest.TestCase):
    def setUp(self):
        _reset_auth_state()
        if so.USERS_FILE.exists():
            so.USERS_FILE.unlink()
        self.client = TestClient(so.app)

    # ---------- tiện ích ----------
    def register(self, name="Nguyen An", email="an@test.com", password="secret1"):
        return self.client.post(
            "/api/auth/register", json={"name": name, "email": email, "password": password}
        )

    def login(self, email="an@test.com", password="secret1"):
        return self.client.post("/api/auth/login", json={"email": email, "password": password})

    def auth_header(self, token):
        return {"Authorization": f"Bearer {token}"}

    def register_and_token(self, **kw):
        r = self.register(**kw)
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()["token"]

    # ---------- phục vụ giao diện ----------
    def test_index_serves_html_with_login_screen(self):
        r = self.client.get("/")
        self.assertEqual(r.status_code, 200)
        self.assertIn('id="hc-auth"', r.text)
        self.assertIn('id="app-shell"', r.text)

    def test_info_is_public(self):
        r = self.client.get("/api/info")
        self.assertEqual(r.status_code, 200)

    # ---------- đăng ký ----------
    def test_register_success_returns_token_and_user(self):
        r = self.register()
        self.assertEqual(r.status_code, 200)
        data = r.json()
        self.assertTrue(len(data["token"]) > 20)
        self.assertEqual(data["user"]["email"], "an@test.com")
        self.assertEqual(data["user"]["name"], "Nguyen An")
        self.assertNotIn("pw_hash", data["user"])
        self.assertNotIn("salt", data["user"])

    def test_register_normalizes_email_and_name(self):
        r = self.register(name="  Tran   Binh ", email="  BINH@Test.COM ")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["user"]["email"], "binh@test.com")
        self.assertEqual(r.json()["user"]["name"], "Tran Binh")

    def test_register_validation_errors(self):
        cases = [
            ({"name": "A", "email": "a@b.co", "password": "123456"}, "tên quá ngắn"),
            ({"name": "A" * 51, "email": "a@b.co", "password": "123456"}, "tên quá dài"),
            ({"name": "An", "email": "khong-phai-email", "password": "123456"}, "email sai"),
            ({"name": "An", "email": "a@b", "password": "123456"}, "email thiếu miền"),
            ({"name": "An", "email": "a@b.co", "password": "123"}, "mật khẩu ngắn"),
            ({"name": "An", "email": "a@b.co", "password": "x" * 129}, "mật khẩu quá dài"),
        ]
        for payload, label in cases:
            with self.subTest(label):
                r = self.client.post("/api/auth/register", json=payload)
                self.assertEqual(r.status_code, 400, r.text)
                self.assertIsInstance(r.json()["detail"], str)

    def test_register_duplicate_email_case_insensitive(self):
        self.assertEqual(self.register(email="an@test.com").status_code, 200)
        r = self.register(email="AN@TEST.COM")
        self.assertEqual(r.status_code, 409)

    # ---------- đăng nhập ----------
    def test_login_success(self):
        self.register()
        r = self.login()
        self.assertEqual(r.status_code, 200)
        self.assertIn("token", r.json())

    def test_login_email_is_case_insensitive(self):
        self.register()
        self.assertEqual(self.login(email="AN@Test.com").status_code, 200)

    def test_login_wrong_password_and_unknown_user_same_message(self):
        self.register()
        wrong_pw = self.login(password="sai-mat-khau")
        unknown = self.login(email="khong-ton-tai@test.com")
        self.assertEqual(wrong_pw.status_code, 401)
        self.assertEqual(unknown.status_code, 401)
        # không để lộ email nào đã đăng ký
        self.assertEqual(wrong_pw.json()["detail"], unknown.json()["detail"])

    def test_login_lockout_after_too_many_failures(self):
        self.register()
        for _ in range(so.MAX_FAILED_LOGINS):
            self.assertEqual(self.login(password="sai").status_code, 401)
        locked = self.login(password="secret1")  # đúng mật khẩu nhưng đang bị khóa
        self.assertEqual(locked.status_code, 429)

    def test_lockout_expires(self):
        self.register()
        for _ in range(so.MAX_FAILED_LOGINS):
            self.login(password="sai")
        # giả lập hết thời gian khóa
        so.failed_logins["an@test.com"] = (0, time.time() - 1)
        self.assertEqual(self.login().status_code, 200)

    def test_successful_login_resets_failure_counter(self):
        self.register()
        for _ in range(so.MAX_FAILED_LOGINS - 1):
            self.login(password="sai")
        self.assertEqual(self.login().status_code, 200)
        for _ in range(so.MAX_FAILED_LOGINS - 1):  # đếm lại từ đầu, chưa bị khóa
            self.assertEqual(self.login(password="sai").status_code, 401)

    # ---------- phiên đăng nhập ----------
    def test_me_requires_valid_token(self):
        token = self.register_and_token()
        ok = self.client.get("/api/auth/me", headers=self.auth_header(token))
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(ok.json()["user"]["email"], "an@test.com")

        self.assertEqual(self.client.get("/api/auth/me").status_code, 401)
        bad = self.client.get("/api/auth/me", headers=self.auth_header("token-gia"))
        self.assertEqual(bad.status_code, 401)
        wrong_scheme = self.client.get("/api/auth/me", headers={"Authorization": token})
        self.assertEqual(wrong_scheme.status_code, 401)

    def test_logout_invalidates_token(self):
        token = self.register_and_token()
        h = self.auth_header(token)
        self.assertEqual(self.client.post("/api/auth/logout", headers=h).status_code, 200)
        self.assertEqual(self.client.get("/api/auth/me", headers=h).status_code, 401)

    def test_expired_session_rejected(self):
        token = self.register_and_token()
        so.sessions[token]["exp"] = time.time() - 10
        r = self.client.get("/api/auth/me", headers=self.auth_header(token))
        self.assertEqual(r.status_code, 401)
        self.assertNotIn(token, so.sessions)  # phiên hết hạn bị dọn

    def test_multiple_sessions_for_same_user(self):
        self.register()
        t1 = self.login().json()["token"]
        t2 = self.login().json()["token"]
        self.assertNotEqual(t1, t2)
        self.client.post("/api/auth/logout", headers=self.auth_header(t1))
        self.assertEqual(self.client.get("/api/auth/me", headers=self.auth_header(t1)).status_code, 401)
        self.assertEqual(self.client.get("/api/auth/me", headers=self.auth_header(t2)).status_code, 200)

    # ---------- phân quyền các API dữ liệu ----------
    def test_protected_endpoints_return_401_without_token(self):
        requests = [
            ("get", "/api/profile", None),
            ("put", "/api/profile", {"year": "Uni"}),
            ("post", "/api/profile/preset/Growth", None),
            ("get", "/api/competitions", None),
            ("get", "/api/competitions/compare?id_a=1&id_b=3", None),
            ("get", "/api/matches", None),
            ("get", "/api/plan/3", None),
            ("post", "/api/plan/checklist", {"competition_id": 3, "item_index": 0, "done": True}),
            ("post", "/api/extract", {"text": "abc"}),
            ("post", "/api/extract/add", {"text": "abc"}),
        ]
        for method, path, body in requests:
            with self.subTest(f"{method.upper()} {path}"):
                kw = {"json": body} if body is not None else {}
                r = getattr(self.client, method)(path, **kw)
                self.assertEqual(r.status_code, 401, r.text)

    def test_protected_endpoints_work_with_token(self):
        h = self.auth_header(self.register_and_token())
        self.assertEqual(self.client.get("/api/profile", headers=h).status_code, 200)
        self.assertEqual(self.client.get("/api/competitions", headers=h).status_code, 200)
        self.assertEqual(self.client.get("/api/matches", headers=h).status_code, 200)
        self.assertEqual(self.client.get("/api/plan/3", headers=h).status_code, 200)
        r = self.client.post("/api/extract", headers=h, json={"text": "Cuộc thi Demo\nHạn đăng ký: 20/05/2026"})
        self.assertEqual(r.status_code, 200)

    # ---------- dữ liệu riêng theo từng tài khoản ----------
    def test_new_user_gets_default_profile(self):
        h = self.auth_header(self.register_and_token())
        p = self.client.get("/api/profile", headers=h).json()
        self.assertEqual(p["year"], "Uni")
        self.assertEqual(p["interests"], [])

    def test_preset_changes_only_current_user_profile(self):
        h1 = self.auth_header(self.register_and_token(email="a@test.com"))
        h2 = self.auth_header(self.register_and_token(email="b@test.com", name="Binh Le"))
        r = self.client.post("/api/profile/preset/Challenger", headers=h1)
        self.assertEqual(r.status_code, 200)
        p1 = self.client.get("/api/profile", headers=h1).json()
        p2 = self.client.get("/api/profile", headers=h2).json()
        self.assertEqual(p1["exp"], so.PRESETS["Challenger"]["exp"])
        self.assertNotEqual(p1, p2)  # user 2 không bị ảnh hưởng

    def test_unknown_preset_returns_404(self):
        h = self.auth_header(self.register_and_token())
        self.assertEqual(self.client.post("/api/profile/preset/KhongCo", headers=h).status_code, 404)

    def test_update_profile_sanitizes_and_persists(self):
        h = self.auth_header(self.register_and_token())
        payload = {
            "year": "Uni",
            "interests": [so.FIELDS[0], "Lĩnh vực không tồn tại"],
            "skills": {so.SKILLS[0]: 99, "Kỹ năng lạ": 2},
            "exp": 3,
            "goal": "grow",
            "hrs": 6,
            "team": "team",
        }
        r = self.client.put("/api/profile", headers=h, json=payload)
        self.assertEqual(r.status_code, 200, r.text)
        p = self.client.get("/api/profile", headers=h).json()
        self.assertEqual(p["interests"], [so.FIELDS[0]])  # lọc giá trị lạ
        self.assertEqual(p["skills"], {so.SKILLS[0]: 3})  # kẹp về tối đa 3, bỏ kỹ năng lạ

    def test_update_profile_rejects_invalid_values(self):
        h = self.auth_header(self.register_and_token())
        base = {"year": "Uni", "interests": [], "skills": {}, "exp": 1, "goal": "grow", "hrs": 5, "team": "team"}
        for field, bad in [("year", "XYZ"), ("goal", "xyz"), ("team", "xyz")]:
            with self.subTest(field):
                r = self.client.put("/api/profile", headers=h, json={**base, field: bad})
                self.assertEqual(r.status_code, 400, r.text)

    def test_checklist_is_per_user(self):
        h1 = self.auth_header(self.register_and_token(email="a@test.com"))
        h2 = self.auth_header(self.register_and_token(email="b@test.com", name="Binh Le"))
        r = self.client.post(
            "/api/plan/checklist", headers=h1, json={"competition_id": 3, "item_index": 0, "done": True}
        )
        self.assertEqual(r.status_code, 200)
        plan1 = self.client.get("/api/plan/3", headers=h1).json()
        plan2 = self.client.get("/api/plan/3", headers=h2).json()
        self.assertTrue(plan1["checklist"][0]["done"])
        self.assertFalse(plan2["checklist"][0]["done"])

    def test_matches_depend_on_user_profile(self):
        h1 = self.auth_header(self.register_and_token(email="a@test.com"))
        h2 = self.auth_header(self.register_and_token(email="b@test.com", name="Binh Le"))
        self.client.post("/api/profile/preset/Challenger", headers=h2)
        m1 = self.client.get("/api/matches", headers=h1).json()
        m2 = self.client.get("/api/matches", headers=h2).json()
        self.assertNotEqual(m1, m2)

    # ---------- lưu trữ ----------
    def test_users_are_saved_to_file_without_plaintext_password(self):
        self.register(password="matkhau-rat-bi-mat")
        self.assertTrue(so.USERS_FILE.exists())
        raw = so.USERS_FILE.read_text(encoding="utf-8")
        self.assertNotIn("matkhau-rat-bi-mat", raw)
        data = json.loads(raw)
        self.assertIn("an@test.com", data)
        self.assertIn("pw_hash", data["an@test.com"])
        self.assertIn("salt", data["an@test.com"])

    def test_users_reload_from_file(self):
        self.register()
        so.users_db.clear()
        so.load_users()
        self.assertIn("an@test.com", so.users_db)
        self.assertEqual(self.login().status_code, 200)  # vẫn đăng nhập được sau khi nạp lại


if __name__ == "__main__":
    unittest.main(verbosity=2)