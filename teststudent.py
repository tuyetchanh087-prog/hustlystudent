

"""
Bộ kiểm thử tự động cho Hustly Compass Backend (studentobject-v2.py).
Chạy trực tiếp:
    python test_studentobject.py
Hoặc với pytest:
    pytest test_studentobject.py -v
"""

import importlib.util
import unittest
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parent / "studentobject-v2.py"
spec = importlib.util.spec_from_file_location("studentobject_v2", MODULE_PATH)
so = importlib.util.module_from_spec(spec)
spec.loader.exec_module(so)


class TestHustlyCompassAIWorkflow(unittest.TestCase):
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
        self.assertTrue(len(res["warnings"]) >= 2)  # unmatched criterion + != 100%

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

    def test_api_routes(self):
        info = so.api_info()
        self.assertEqual(info["version"], "2.1.0")
        matches = so.get_matches()
        self.assertIn("portfolio", matches)
        self.assertIn("ineligible", matches)
        plan = so.get_plan(3)
        self.assertEqual(len(plan["phases"]), 4)
        self.assertTrue(len(plan["checklist"]) >= 4)
        self.assertTrue(len(plan["teammate_suggestions"]) <= 3)
        for tm in plan["teammate_suggestions"]:
            self.assertIn("covers_gaps", tm)


if __name__ == "__main__":
    unittest.main(verbosity=2)
