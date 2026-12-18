"""
Hustly Compass – AI Workflow, Backend Service & Web Server (FastAPI)
Vai trò: Member 2 – AI & Technical Lead / AI Engineer

Bao gồm đầy đủ 7 đầu việc:
1. Thiết kế dữ liệu đầu vào (Schema Pydantic chuẩn, xử lý dữ liệu thiếu -> None / Not disclosed)
2. Logic trích xuất thể lệ (rule + regex, trích dẫn dòng nguồn & snippet gốc, cảnh báo trường thiếu/lệch 100%)
3. Eligibility validation (kiểm tra hạn, đối tượng, quy mô đội, trả chi tiết pass/fail + mã lý do)
4. AI recommendation engine (chấm điểm có trọng số, breakdown minh bạch, phân nhóm Starter/Best-fit/Stretch)
5. Explanation & action plan (liên kết trực tiếp gap -> bài tập -> lộ trình 4 giai đoạn -> gợi ý teammate)
6. Kiểm thử với bộ dữ liệu cuộc thi (kèm file test_studentobject.py chạy bằng unittest hoặc pytest)
7. Tích hợp frontend + backend (FastAPI + CORS + JSON API contract + phục vụ giao diện web)
8. Xác thực người dùng: đăng ký / đăng nhập / đăng xuất (mật khẩu băm PBKDF2, token phiên,
   hồ sơ & checklist lưu riêng theo từng tài khoản, lưu file hustly_users.json cạnh file .py)

Chạy trực tiếp trong PyCharm (nút Run) hoặc Terminal:
    python studentobject.py

Chạy bộ kiểm thử tự động:
    python test_studentobject.py
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import socket
import threading
import time
import webbrowser
from datetime import date, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

# =============================================================================
# 1. HẰNG SỐ & THIẾT KẾ DỮ LIỆU ĐẦU VÀO (SYNTHETIC DATA)
# =============================================================================

SKILLS: List[str] = [
    "Python",
    "Data Analysis",
    "Market Research",
    "Finance",
    "Strategy",
    "Presentation",
    "UI/UX",
    "Marketing",
]

FIELDS: List[str] = [
    "AI & Tech",
    "Business Case",
    "Startup",
    "Marketing",
    "Data",
    "Design",
]

SKILL_LEVELS: List[str] = ["Chưa biết", "Cơ bản", "Khá", "Thành thạo"]
VALID_YEARS = {"HS", "Uni", "Pro"}
VALID_GOALS = {"start", "grow", "challenge"}
VALID_TEAMS = {"team", "solo"}

SKILL_EXERCISES: Dict[str, str] = {
    "Python": "Viết một script xử lý CSV 100 dòng và xuất báo cáo.",
    "Data Analysis": "Phân tích bộ dữ liệu mẫu, nêu 3 insight kèm biểu đồ.",
    "Market Research": "Làm bài market sizing (TAM/SAM/SOM) cho một sản phẩm bất kỳ.",
    "Finance": "Lập mô hình doanh thu - chi phí 12 tháng và điểm hòa vốn.",
    "Strategy": "Viết khuyến nghị chiến lược 1 trang theo khung Vấn đề - Giải pháp - Rủi ro.",
    "Presentation": "Thuyết trình thử 5 phút, nhờ bạn chấm theo rubric.",
    "UI/UX": "Vẽ wireframe 3 màn hình cho một luồng chính và test với 1 người.",
    "Marketing": "Xây kế hoạch ra mắt 4 tuần với kênh, thông điệp và KPI.",
}

SKILL_MAPPING_RULES: List[Tuple[re.Pattern, str]] = [
    (re.compile(r"python|code|lập trình|kỹ thuật", re.IGNORECASE), "Python"),
    (re.compile(r"dữ liệu|data|phân tích", re.IGNORECASE), "Data Analysis"),
    (re.compile(r"thị trường|research", re.IGNORECASE), "Market Research"),
    (re.compile(r"tài chính|finance|khả thi", re.IGNORECASE), "Finance"),
    (re.compile(r"chiến lược|giải pháp|strategy", re.IGNORECASE), "Strategy"),
    (re.compile(r"thuyết trình|pitch|trình bày|present", re.IGNORECASE), "Presentation"),
    (re.compile(r"ux|ui|thiết kế|sản phẩm", re.IGNORECASE), "UI/UX"),
    (re.compile(r"marketing|truyền thông", re.IGNORECASE), "Marketing"),
]


def _offset_date(n: int) -> str:
    return (date.today() + timedelta(days=n)).isoformat()


def _days_until(date_str: str) -> int:
    try:
        target = date.fromisoformat(date_str)
    except ValueError:
        return 0
    return (target - date.today()).days


# Dữ liệu cuộc thi giả lập (None = Not disclosed)
INITIAL_COMPETITIONS: List[dict] = [
    {
        "id": 1,
        "n": "AI Impact Hackathon",
        "o": "CLB AI (giả lập)",
        "f": "AI & Tech",
        "d": _offset_date(34),
        "t": [2, 4],
        "lv": 2,
        "a": ["Uni", "Pro"],
        "hr": 40,
        "r": {"Python": 30, "Data Analysis": 20, "UI/UX": 15, "Strategy": 15, "Presentation": 20},
        "st": [
            {"s": 2025, "reg": 500, "valid": 480, "adv": 50, "sel": 10},
            {"s": 2024, "reg": 310, "valid": 300, "adv": 45, "sel": 8},
        ],
        "src": "Booklet mùa 2025 (giả lập)",
    },
    {
        "id": 2,
        "n": "Case Challenge Retail",
        "o": "Trường KT (giả lập)",
        "f": "Business Case",
        "d": _offset_date(21),
        "t": [3, 4],
        "lv": 1,
        "a": ["Uni"],
        "hr": 25,
        "r": {"Market Research": 25, "Strategy": 25, "Finance": 15, "Presentation": 15, "Data Analysis": 20},
        "st": [{"s": 2025, "reg": 120, "valid": 120, "adv": 40, "sel": 5}],
        "src": "Fanpage organizer 2025 (giả lập)",
    },
    {
        "id": 3,
        "n": "Data Storytelling Cup",
        "o": "Data Club (giả lập)",
        "f": "Data",
        "d": _offset_date(45),
        "t": [1, 2],
        "lv": 1,
        "a": ["HS", "Uni"],
        "hr": 20,
        "r": {"Data Analysis": 40, "Python": 20, "Presentation": 25, "UI/UX": 15},
        "st": [
            {"s": 2025, "reg": 260, "valid": 240, "adv": 80, "sel": 3},
            {"s": 2024, "reg": 180, "valid": None, "adv": None, "sel": 3},
        ],
        "src": "Báo cáo tổng kết 2025 (giả lập)",
    },
    {
        "id": 4,
        "n": "National Startup Pitch",
        "o": "Quỹ ươm tạo (giả lập)",
        "f": "Startup",
        "d": _offset_date(60),
        "t": [2, 5],
        "lv": 3,
        "a": ["Uni", "Pro"],
        "hr": 60,
        "r": {"Strategy": 25, "Finance": 25, "Market Research": 20, "Presentation": 30},
        "st": [{"s": 2025, "reg": 2625, "valid": None, "adv": 50, "sel": 3}],
        "src": "Thông cáo báo chí 2025 (giả lập)",
    },
    {
        "id": 5,
        "n": "Green Brand Marketing",
        "o": "AIESEC (giả lập)",
        "f": "Marketing",
        "d": _offset_date(28),
        "t": [2, 3],
        "lv": 2,
        "a": ["Uni"],
        "hr": 30,
        "r": {"Marketing": 35, "Market Research": 20, "Presentation": 20, "Strategy": 25},
        "st": [
            {"s": 2024, "reg": 1700, "valid": 1600, "adv": 160, "sel": 20},
            {"s": 2025, "reg": 2103, "valid": 2000, "adv": 150, "sel": 20},
        ],
        "src": "Tổng kết mùa 1-2 (giả lập)",
    },
    {
        "id": 6,
        "n": "Student UX Sprint",
        "o": "Design Guild (giả lập)",
        "f": "Design",
        "d": _offset_date(17),
        "t": [1, 1],
        "lv": 1,
        "a": ["HS", "Uni"],
        "hr": 18,
        "r": {"UI/UX": 50, "Presentation": 25, "Marketing": 25},
        "st": [],
        "src": "Chưa công bố",
    },
    {
        "id": 7,
        "n": "FinTech Data Challenge",
        "o": "Ngân hàng X (giả lập)",
        "f": "Data",
        "d": _offset_date(50),
        "t": [2, 3],
        "lv": 3,
        "a": ["Uni", "Pro"],
        "hr": 55,
        "r": {"Python": 25, "Data Analysis": 30, "Finance": 30, "Presentation": 15},
        "st": [{"s": 2025, "reg": 900, "valid": 850, "adv": 30, "sel": 6}],
        "src": "Booklet 2025 (giả lập)",
    },
    {
        "id": 8,
        "n": "Hack for Campus",
        "o": "Hustly Hack (giả lập)",
        "f": "AI & Tech",
        "d": _offset_date(-3),
        "t": [2, 3],
        "lv": 1,
        "a": ["Uni"],
        "hr": 30,
        "r": {"Python": 35, "UI/UX": 25, "Presentation": 40},
        "st": [{"s": 2025, "reg": 80, "valid": 80, "adv": 20, "sel": 3}],
        "src": "Giả lập",
    },
]

TEAMMATES: List[dict] = [
    {"n": "Linh (giả lập)", "s": {"Finance": 3, "Strategy": 2, "Python": 0}},
    {"n": "Khoa (giả lập)", "s": {"Python": 3, "Data Analysis": 3, "UI/UX": 1}},
    {"n": "An (giả lập)", "s": {"UI/UX": 3, "Marketing": 2, "Presentation": 2}},
    {"n": "Bảo (giả lập)", "s": {"Market Research": 3, "Marketing": 3, "Finance": 1}},
]

PRESETS: Dict[str, dict] = {
    "Beginner": {
        "year": "Uni",
        "interests": ["Design"],
        "skills": {"UI/UX": 1, "Presentation": 1},
        "exp": 0,
        "goal": "start",
        "hrs": 5,
        "team": "team",
    },
    "Growth": {
        "year": "Uni",
        "interests": ["Data", "Business Case"],
        "skills": {"Python": 2, "Data Analysis": 2, "Presentation": 3, "Finance": 1, "Market Research": 1},
        "exp": 2,
        "goal": "grow",
        "hrs": 8,
        "team": "team",
    },
    "Challenger": {
        "year": "Uni",
        "interests": ["Startup", "AI & Tech"],
        "skills": {
            "Python": 3,
            "Data Analysis": 3,
            "Strategy": 3,
            "Finance": 2,
            "Presentation": 3,
            "Market Research": 2,
        },
        "exp": 5,
        "goal": "challenge",
        "hrs": 12,
        "team": "team",
    },
}

# =============================================================================
# 2. MODELS (PYDANTIC SCHEMAS)
# =============================================================================


class Profile(BaseModel):
    year: str = Field(default="Uni", description="HS | Uni | Pro")
    interests: List[str] = Field(default_factory=list)
    skills: Dict[str, int] = Field(default_factory=dict)
    exp: int = Field(default=2, ge=0, le=8)
    goal: str = Field(default="grow", description="start | grow | challenge")
    hrs: int = Field(default=8, ge=1, le=30)
    team: str = Field(default="team", description="team | solo")


class ExtractRequest(BaseModel):
    text: str


class AddFromExtractRequest(BaseModel):
    text: str
    field: str = "Business Case"
    level: int = Field(default=2, ge=1, le=3)
    estimated_hours: int = Field(default=30, ge=1)


class ChecklistToggleRequest(BaseModel):
    competition_id: int
    item_index: int
    done: bool


class RegisterRequest(BaseModel):
    name: str
    email: str
    password: str


class LoginRequest(BaseModel):
    email: str
    password: str


# =============================================================================
# 3. TRẠNG THÁI TRONG BỘ NHỚ (IN-MEMORY STORE)
# =============================================================================

competition_pool: List[dict] = [dict(c) for c in INITIAL_COMPETITIONS]
# (Giữ lại để tương thích bộ test cũ. Khi chạy web, hồ sơ & checklist được lưu riêng theo từng tài khoản.)
current_profile: Profile = Profile(**PRESETS["Growth"])
checklist_state: Dict[str, bool] = {}
event_log: Dict[str, int] = {}


def log_event(name: str) -> None:
    safe_name = re.sub(r"[^a-zA-Z0-9_-]", "", name)[:40] or "unknown"
    event_log[safe_name] = event_log.get(safe_name, 0) + 1


# =============================================================================
# 3b. XÁC THỰC NGƯỜI DÙNG (ĐĂNG KÝ / ĐĂNG NHẬP)
# =============================================================================

USERS_FILE = Path(__file__).resolve().parent / "hustly_users.json"
SESSION_TTL_SECONDS = 7 * 24 * 3600  # phiên đăng nhập sống 7 ngày
PBKDF2_ITERATIONS = 200_000
MAX_FAILED_LOGINS = 5  # sai quá 5 lần -> khóa tạm
LOCKOUT_SECONDS = 60
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

users_db: Dict[str, dict] = {}  # email (lowercase) -> bản ghi người dùng
sessions: Dict[str, dict] = {}  # token -> {"email": ..., "exp": ...}
failed_logins: Dict[str, Tuple[int, float]] = {}  # email -> (số lần sai, thời điểm hết khóa)
_store_lock = threading.RLock()


def _dump(model: BaseModel) -> dict:
    """Tương thích Pydantic v1 và v2."""
    return model.model_dump() if hasattr(model, "model_dump") else model.dict()


def _hash_password(password: str, salt_hex: Optional[str] = None) -> Tuple[str, str]:
    salt = bytes.fromhex(salt_hex) if salt_hex else secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return salt.hex(), digest.hex()


def _verify_password(password: str, salt_hex: str, hash_hex: str) -> bool:
    _, candidate = _hash_password(password, salt_hex)
    return hmac.compare_digest(candidate, hash_hex)


def load_users() -> None:
    if not USERS_FILE.exists():
        return
    try:
        data = json.loads(USERS_FILE.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            users_db.update(data)
    except (OSError, ValueError) as exc:
        print(f"[auth] Không đọc được {USERS_FILE.name}: {exc}", flush=True)


def save_users() -> None:
    with _store_lock:
        tmp = USERS_FILE.with_suffix(".tmp")
        try:
            tmp.write_text(json.dumps(users_db, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(tmp, USERS_FILE)
        except OSError as exc:
            print(f"[auth] Không ghi được {USERS_FILE.name}: {exc}", flush=True)


def _public_user(rec: dict) -> dict:
    return {"name": rec["name"], "email": rec["email"], "created_at": rec.get("created_at")}


def _create_session(email: str) -> str:
    now = time.time()
    with _store_lock:
        for tok in [t for t, v in sessions.items() if v["exp"] < now]:
            sessions.pop(tok, None)
        token = secrets.token_urlsafe(32)
        sessions[token] = {"email": email, "exp": now + SESSION_TTL_SECONDS}
    return token


def _extract_token(authorization: Optional[str]) -> str:
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return ""


def get_current_user(authorization: Optional[str] = Header(default=None)) -> dict:
    """Dependency: yêu cầu token hợp lệ, trả về bản ghi người dùng."""
    token = _extract_token(authorization)
    with _store_lock:
        sess = sessions.get(token)
        if not sess or sess["exp"] < time.time():
            sessions.pop(token, None)
            raise HTTPException(
                status_code=401,
                detail="Phiên đăng nhập không hợp lệ hoặc đã hết hạn. Vui lòng đăng nhập lại.",
            )
        rec = users_db.get(sess["email"])
    if rec is None:
        raise HTTPException(status_code=401, detail="Tài khoản không tồn tại.")
    return rec


def user_profile(rec: dict) -> Profile:
    return Profile(**rec.get("profile", {}))


load_users()


# =============================================================================
# 4. AI WORKFLOW & LOGIC ENGINE (VERIFIABLE / EXPLAINABLE)
# =============================================================================


def _exp_level(exp: int) -> int:
    if exp < 1:
        return 1
    if exp < 3:
        return 2
    return 3


def advancement_rate(stat: dict) -> Optional[float]:
    if stat.get("adv") is not None and stat.get("valid"):
        return stat["adv"] / stat["valid"]
    return None


def applicant_to_selected_ratio(stat: dict) -> Optional[float]:
    if stat.get("valid") and stat.get("sel"):
        return stat["valid"] / stat["sel"]
    return None


def to_skill(criterion_name: str) -> Optional[str]:
    for pattern, skill_name in SKILL_MAPPING_RULES:
        if pattern.search(criterion_name):
            return skill_name
    return None


def format_competition_stats(comp: dict) -> dict:
    seasons = sorted(comp.get("st", []), key=lambda x: x["s"], reverse=True)
    if not seasons:
        return {"has_data": False, "latest": None}

    latest = seasons[0]
    ar = advancement_rate(latest)
    asr = applicant_to_selected_ratio(latest)
    trend = None
    if len(seasons) > 1 and seasons[1].get("reg"):
        trend = round((latest["reg"] / seasons[1]["reg"] - 1) * 100)

    return {
        "has_data": True,
        "season": latest["s"],
        "registered": latest.get("reg"),
        "valid": latest.get("valid"),
        "advancement_rate_pct": round(ar * 100) if ar is not None else None,
        "adv": latest.get("adv"),
        "applicant_to_selected_ratio": round(asr, 1) if asr is not None else None,
        "trend_pct": trend,
        "compared_to_season": seasons[1]["s"] if len(seasons) > 1 else None,
    }


def validate_eligibility(comp: dict, profile: Profile) -> Tuple[bool, List[dict]]:
    """Eligibility validation tách riêng để dễ kiểm thử và hiển thị lý do."""
    left = _days_until(comp["d"])
    checks = [
        {
            "code": "deadline",
            "ok": left >= 0,
            "text": f"Còn {left} ngày đến hạn" if left >= 0 else "Đã hết hạn đăng ký",
        },
        {
            "code": "audience",
            "ok": profile.year in comp["a"],
            "text": f"Đối tượng: {'/'.join(comp['a'])}"
            + ("" if profile.year in comp["a"] else f" (bạn: {profile.year})"),
        },
        {
            "code": "team_size",
            "ok": not (profile.team == "solo" and comp["t"][0] > 1),
            "text": f"Quy mô đội {comp['t'][0]}–{comp['t'][1]}"
            + (" (bạn chọn thi cá nhân)" if profile.team == "solo" and comp["t"][0] > 1 else ""),
        },
    ]
    return all(x["ok"] for x in checks), checks


def evaluate_competition(comp: dict, profile: Profile) -> dict:
    """AI recommendation engine + explanation có thể kiểm chứng."""
    left = _days_until(comp["d"])
    passed, eligibility = validate_eligibility(comp, profile)

    interest = 1.0 if comp["f"] in profile.interests else 0.3
    ws = sum(comp["r"].values()) or 1
    skill = sum(w * max(0, min(profile.skills.get(k, 0), 3)) / 3 for k, w in comp["r"].items()) / ws

    wk = max(left, 1) / 7
    cap = wk * profile.hrs
    time_fit = min(1.0, cap / comp["hr"])
    exp_lvl = _exp_level(profile.exp)
    exp_fit = max(0.0, 1.0 - max(0, comp["lv"] - exp_lvl) * 0.35)
    ready = 0.5 * time_fit + 0.5 * exp_fit

    gaps = []
    for k, w in comp["r"].items():
        have = max(0, min(profile.skills.get(k, 0), 3))
        need = min(3, comp["lv"] + (1 if w >= 30 else 0))
        gap = max(0, need - have)
        gaps.append({
            "skill": k,
            "weight": w,
            "have": have,
            "need": need,
            "gap": gap,
            "exercise": SKILL_EXERCISES.get(k, "Luyện tập thực hành theo rubric.") if gap > 0 else None,
        })
    gaps.sort(key=lambda g: g["gap"] * g["weight"], reverse=True)

    seasons = sorted(comp.get("st", []), key=lambda x: x["s"], reverse=True)
    ar = advancement_rate(seasons[0]) if seasons else None
    if ar is None:
        selectivity = None
    elif ar < 0.15:
        selectivity = "Chọn lọc cao"
    elif ar < 0.35:
        selectivity = "Trung bình"
    else:
        selectivity = "Tương đối rộng"

    overall = 0.25 * interest + 0.4 * skill + 0.35 * ready
    if comp["lv"] > exp_lvl:
        category = "Stretch"
    elif comp["lv"] == 1 and exp_lvl <= 2:
        category = "Starter"
    else:
        category = "Best-fit"

    why = [
        f"Lĩnh vực {comp['f']} nằm trong mối quan tâm của bạn."
        if interest == 1.0
        else f"Lĩnh vực {comp['f']} chưa nằm trong mối quan tâm đã chọn."
    ]
    top_skills = [g["skill"] for g in gaps if g["gap"] == 0][:2]
    low_skills = [g["skill"] for g in gaps if g["gap"] > 0][:2]
    if top_skills:
        why.append(f"Kỹ năng đã đáp ứng: {', '.join(top_skills)}.")
    if low_skills:
        why.append(f"Cần bù: {', '.join(low_skills)}.")
    if time_fit < 1:
        why.append(f"Thời gian chuẩn bị (~{round(cap)}h) thấp hơn mức ước tính {comp['hr']}h.")
    else:
        why.append(f"Đủ thời gian: ~{round(cap)}h so với {comp['hr']}h ước tính.")
    if comp["lv"] > exp_lvl:
        why.append("Yêu cầu kinh nghiệm cao hơn mức hiện tại: phù hợp để thử sức.")

    return {
        "competition": comp,
        "eligibility": eligibility,
        "pass": passed,
        "interest": round(interest, 4),
        "skill": round(skill, 4),
        "ready": round(ready, 4),
        "score_breakdown": {
            "formula": "0.25 * interest + 0.40 * skill + 0.35 * ready",
            "interest_weighted": round(0.25 * interest, 4),
            "skill_weighted": round(0.40 * skill, 4),
            "ready_weighted": round(0.35 * ready, 4),
            "time_fit": round(time_fit, 4),
            "exp_fit": round(exp_fit, 4),
            "available_hours": round(cap, 1),
            "required_hours": comp["hr"],
        },
        "selectivity": selectivity,
        "advancement_rate": round(ar, 4) if ar is not None else None,
        "overall": round(overall, 4),
        "overall_pct": round(overall * 100),
        "category": category,
        "why": why,
        "gaps": gaps,
        "days_left": left,
    }


def extract_rules(txt: str) -> dict:
    """Trích xuất thể lệ kèm dòng nguồn (src), snippet gốc và cảnh báo kiểm chứng."""
    lines = [s.strip() for s in txt.splitlines() if s.strip()]
    out: dict = {"rubric": [], "warnings": [], "missing_fields": []}

    for idx, line in enumerate(lines, start=1):
        if "name" not in out and idx == 1:
            out["name"] = {"value": line, "src": idx, "line": line}

        if "deadline" not in out and re.search(r"hạn|deadline", line, re.IGNORECASE):
            m = re.search(r"(\d{1,2})/(\d{1,2})/(\d{4})", line)
            if m:
                day_i, mon_i, yr_i = int(m.group(1)), int(m.group(2)), int(m.group(3))
                try:
                    valid_iso = date(yr_i, mon_i, day_i).isoformat()
                    out["deadline"] = {"value": valid_iso, "src": idx, "line": line}
                except ValueError:
                    out["warnings"].append(f"Dòng {idx}: ngày hạn đăng ký không hợp lệ ({m.group(0)}).")

        if "team" not in out:
            m = re.search(r"(\d+)\s*[–-]\s*(\d+)\s*(thành viên|người)", line, re.IGNORECASE)
            if m:
                lo, hi = int(m.group(1)), int(m.group(2))
                if lo <= hi:
                    out["team"] = {"value": [lo, hi], "src": idx, "line": line}
                else:
                    out["warnings"].append(f"Dòng {idx}: quy mô đội không hợp lệ ({lo}–{hi}).")

        if (
            "audience" not in out
            and re.search(r"sinh viên|học sinh", line, re.IGNORECASE)
            and re.search(r"(đối tượng|dành cho|điều kiện)", line, re.IGNORECASE)
        ):
            has_hs = bool(re.search(r"học sinh", line, re.IGNORECASE))
            has_sv = bool(re.search(r"sinh viên", line, re.IGNORECASE))
            aud = ["HS", "Uni"] if (has_hs and has_sv) else (["HS"] if has_hs else ["Uni"])
            out["audience"] = {"value": aud, "src": idx, "line": line}

        if "prize" not in out and re.search(r"giải", line, re.IGNORECASE):
            if re.search(r"[\d.,]+\s*(triệu|đ|vnđ)", line, re.IGNORECASE):
                out["prize"] = {"value": line, "src": idx, "line": line}

        m_rub = re.match(r"^[-•*\d.\s]*(.+?)\s*[:\-–]\s*(\d{1,3})\s*%", line)
        if m_rub:
            crit = m_rub.group(1).strip()
            mapped = to_skill(crit)
            if mapped is None:
                out["warnings"].append(f"Dòng {idx}: tiêu chí '{crit}' chưa map được sang kỹ năng chuẩn.")
            out["rubric"].append(
                {
                    "criterion": crit,
                    "weight": int(m_rub.group(2)),
                    "mapped_skill": mapped,
                    "src": idx,
                    "line": line,
                }
            )

    out["rubric_weight_sum"] = sum(item["weight"] for item in out["rubric"])
    if out["rubric"] and out["rubric_weight_sum"] != 100:
        out["warnings"].append(
            f"Tổng trọng số rubric hiện là {out['rubric_weight_sum']}% (khác 100%). Cần organizer xác nhận."
        )

    for key in ["name", "deadline", "team", "audience", "prize"]:
        if key not in out:
            out["missing_fields"].append(key)
    if not out["rubric"]:
        out["missing_fields"].append("rubric")

    return out


# =============================================================================
# 5. GIAO DIỆN WEB (FRONTEND)
# =============================================================================

BASE_DIR = Path(__file__).resolve().parent
HTML_CANDIDATES = [
    BASE_DIR / "hustly_compass-hustly-style.html",
    BASE_DIR / "hustly_compass-v2.html",
    BASE_DIR / "hustly_compass.html",
]

EMBEDDED_HTML = r"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>Hustly Compass – Competition Intelligence & Readiness</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap">
<style>
  :root {
    --bg: #070b14;
    --surface: #0e1525;
    --surface-2: #141e33;
    --surface-3: #1a2640;
    --text: #f1f5f9;
    --muted: #94a3b8;
    --border: rgba(148, 163, 184, 0.16);
    --primary: #3b82f6;
    --primary-hover: #2563eb;
    --primary-soft: rgba(59, 130, 246, 0.16);
    --accent: #38bdf8;
    --accent-soft: rgba(56, 189, 248, 0.14);
    --ok: #22c55e;
    --ok-soft: rgba(34, 197, 94, 0.14);
    --warn: #f59e0b;
    --warn-soft: rgba(245, 158, 11, 0.14);
    --danger: #ef4444;
    --danger-soft: rgba(239, 68, 68, 0.15);
    --radius: 14px;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    font-family: "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    background: var(--bg);
    color: var(--text);
    line-height: 1.55;
    font-size: 14px;
  }
  a { color: var(--accent); text-decoration: none; }
  a:hover { text-decoration: underline; }

  /* Top Navigation Bar (Hustly Space style) */
  header.topbar {
    position: sticky;
    top: 0;
    z-index: 30;
    background: rgba(7, 11, 20, 0.88);
    backdrop-filter: blur(12px);
    border-bottom: 1px solid var(--border);
  }
  .topbar-inner {
    max-width: 1320px;
    margin: 0 auto;
    padding: 12px 20px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
    flex-wrap: wrap;
  }
  .brand-wrap { display: flex; align-items: center; gap: 22px; flex-wrap: wrap; }
  .brand {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    font-weight: 800;
    font-size: 18px;
    letter-spacing: -0.02em;
    color: #fff;
  }
  .brand-sub {
    font-size: 11px;
    font-weight: 600;
    color: var(--accent);
    background: var(--accent-soft);
    border: 1px solid rgba(56, 189, 248, 0.25);
    padding: 2px 8px;
    border-radius: 999px;
  }
  nav.nav-tabs { display: flex; align-items: center; gap: 6px; overflow-x: auto; }
  .nav-btn {
    background: transparent;
    border: 1px solid transparent;
    color: var(--muted);
    padding: 7px 13px;
    border-radius: 10px;
    font-size: 13.5px;
    font-weight: 600;
    cursor: pointer;
    white-space: nowrap;
    transition: all 0.15s ease;
  }
  .nav-btn:hover { color: #fff; background: var(--surface-2); }
  .nav-btn.active {
    color: #fff;
    background: var(--surface-2);
    border-color: rgba(59, 130, 246, 0.45);
  }

  .status-pill {
    display: inline-flex;
    align-items: center;
    gap: 7px;
    font-size: 12px;
    color: #cbd5e1;
    background: var(--surface);
    border: 1px solid var(--border);
    padding: 5px 11px;
    border-radius: 999px;
  }
  .dot { width: 8px; height: 8px; border-radius: 50%; background: var(--ok); display: inline-block; }
  .dot.err { background: var(--danger); }

  .wrap { max-width: 1320px; margin: 0 auto; padding: 20px; }

  /* Search & Quick Banner */
  .search-row {
    display: flex;
    gap: 10px;
    margin-bottom: 16px;
  }
  .search-input {
    flex: 1;
    background: var(--surface);
    border: 1px solid var(--border);
    color: var(--text);
    padding: 11px 14px;
    border-radius: 12px;
    font-size: 13.5px;
  }
  .search-input:focus { outline: 2px solid rgba(59, 130, 246, 0.35); border-color: var(--primary); }

  /* 3-Column Hustly Layout */
  .layout-3col {
    display: grid;
    grid-template-columns: 250px minmax(0, 1fr) 295px;
    gap: 18px;
    align-items: start;
  }
  @media (max-width: 1080px) {
    .layout-3col { grid-template-columns: 1fr; }
  }

  .panel, .card {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: 16px;
    margin-bottom: 14px;
  }
  .panel-title {
    font-size: 13px;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    color: var(--muted);
    margin: 0 0 12px;
  }
  h2 { font-size: 20px; font-weight: 800; margin: 0 0 8px; letter-spacing: -0.015em; }
  h3 { font-size: 15.5px; font-weight: 700; margin: 0 0 8px; }
  .muted { color: var(--muted); font-size: 13px; }
  .row { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
  .between { justify-content: space-between; }
  .grid-2 { display: grid; gap: 14px; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); }

  button, select, input[type=number], textarea { font: inherit; color: var(--text); }
  button {
    cursor: pointer;
    border-radius: 10px;
    border: 1px solid var(--border);
    background: var(--surface-2);
    color: var(--text);
    padding: 7px 13px;
    font-size: 13px;
    font-weight: 600;
    transition: all 0.15s ease;
  }
  button:hover { border-color: rgba(59, 130, 246, 0.6); background: var(--surface-3); }
  button.active, button.primary {
    background: var(--primary);
    border-color: var(--primary);
    color: #fff;
  }
  button.primary:hover { background: var(--primary-hover); border-color: var(--primary-hover); }
  button.pill { border-radius: 999px; }

  .filter-item {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 7px 9px;
    border-radius: 9px;
    cursor: pointer;
    font-size: 13px;
    color: #cbd5e1;
    margin-bottom: 4px;
    border: 1px solid transparent;
  }
  .filter-item:hover { background: var(--surface-2); }
  .filter-item.active {
    background: var(--primary-soft);
    border-color: rgba(59, 130, 246, 0.4);
    color: #fff;
    font-weight: 600;
  }
  .count-pill {
    font-size: 11.5px;
    background: var(--surface-2);
    color: var(--muted);
    padding: 1px 7px;
    border-radius: 999px;
  }

  .badge {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    padding: 3px 9px;
    border-radius: 999px;
    font-size: 11.5px;
    font-weight: 600;
    background: var(--surface-2);
    color: #cbd5e1;
    border: 1px solid var(--border);
  }
  .badge.ok { background: var(--ok-soft); color: #4ade80; border-color: rgba(34, 197, 94, 0.3); }
  .badge.blue { background: var(--primary-soft); color: #93c5fd; border-color: rgba(59, 130, 246, 0.35); }
  .badge.cyan { background: var(--accent-soft); color: #7dd3fc; border-color: rgba(56, 189, 248, 0.35); }
  .badge.warn { background: var(--warn-soft); color: #fbbf24; border-color: rgba(245, 158, 11, 0.35); }
  .badge.danger { background: var(--danger-soft); color: #f87171; border-color: rgba(239, 68, 68, 0.35); }

  .comp-card {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: 16px;
    margin-bottom: 12px;
    transition: border-color 0.15s ease, transform 0.15s ease;
  }
  .comp-card:hover { border-color: rgba(59, 130, 246, 0.45); }
  .comp-thumb {
    width: 72px;
    height: 72px;
    border-radius: 12px;
    background: linear-gradient(135deg, #1d4ed8, #0f172a);
    border: 1px solid rgba(148, 163, 184, 0.22);
    display: flex;
    align-items: center;
    justify-content: center;
    font-weight: 800;
    font-size: 18px;
    color: #fff;
    flex-shrink: 0;
  }
  .comp-body { flex: 1; min-width: 0; }
  .comp-title { font-size: 16.5px; font-weight: 700; margin: 0 0 3px; color: #fff; }

  .side-item {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    padding: 8px 0;
    border-bottom: 1px solid rgba(148, 163, 184, 0.1);
    font-size: 12.5px;
  }
  .side-item:last-child { border-bottom: none; }
  .side-avatar {
    width: 34px;
    height: 34px;
    border-radius: 8px;
    background: var(--surface-2);
    border: 1px solid var(--border);
    display: flex;
    align-items: center;
    justify-content: center;
    font-weight: 700;
    font-size: 11px;
    color: var(--accent);
    flex-shrink: 0;
  }

  .note {
    border-left: 3px solid var(--warn);
    background: var(--warn-soft);
    color: #fde68a;
    padding: 10px 14px;
    border-radius: 0 10px 10px 0;
    font-size: 13px;
    margin: 10px 0 14px;
  }
  .error-box {
    border-left: 3px solid var(--danger);
    background: var(--danger-soft);
    color: #fecaca;
    padding: 12px 14px;
    border-radius: 0 10px 10px 0;
    font-size: 13px;
    margin: 12px 0;
  }
  .bar {
    height: 7px;
    background: var(--surface-2);
    border-radius: 999px;
    overflow: hidden;
    min-width: 80px;
  }
  .bar i { display: block; height: 100%; background: linear-gradient(90deg, var(--primary), var(--accent)); border-radius: 999px; }

  label { display: block; font-weight: 600; font-size: 13px; margin: 12px 0 5px; color: #e2e8f0; }
  input[type=range] { width: 100%; accent-color: var(--primary); cursor: pointer; }
  select, input[type=number], textarea {
    width: 100%;
    padding: 9px 11px;
    border-radius: 10px;
    border: 1px solid var(--border);
    background: var(--surface-2);
    color: var(--text);
  }
  textarea { min-height: 165px; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12.5px; }

  .tw { overflow-x: auto; }
  table { width: 100%; border-collapse: collapse; font-size: 13px; }
  th, td { text-align: left; padding: 7px 8px; border-bottom: 1px solid rgba(148, 163, 184, 0.12); vertical-align: top; }
  th { color: var(--muted); font-weight: 600; }
  .sk-row { display: grid; grid-template-columns: 125px 1fr 86px; gap: 10px; align-items: center; margin-bottom: 8px; font-size: 13px; }
  .phase { border-left: 3px solid var(--primary); padding: 2px 0 2px 12px; margin: 0 0 12px; }
  ul.ck { list-style: none; padding: 0; margin: 0; }
  ul.ck li { padding: 6px 0; border-bottom: 1px dashed rgba(148, 163, 184, 0.14); }
  ul.ck li:last-child { border-bottom: none; }

  .toast {
    position: fixed;
    bottom: 20px;
    right: 20px;
    background: var(--surface-3);
    border: 1px solid rgba(59, 130, 246, 0.45);
    color: #fff;
    padding: 10px 16px;
    border-radius: 10px;
    font-size: 13px;
    box-shadow: 0 10px 28px rgba(0, 0, 0, 0.45);
    opacity: 0;
    transform: translateY(10px);
    transition: all 0.2s ease;
    pointer-events: none;
    z-index: 50;
  }
  .toast.show { opacity: 1; transform: translateY(0); }
  footer {
    border-top: 1px solid var(--border);
    padding: 16px 0 32px;
    color: var(--muted);
    font-size: 12px;
    margin-top: 24px;
  }

  /* ===== Auth (đăng nhập / đăng ký) ===== */
  [hidden] { display: none !important; }
  .auth-screen {
    min-height: 100vh;
    display: grid;
    grid-template-columns: 1.1fr 1fr;
    background:
      radial-gradient(900px 500px at 15% 10%, rgba(59, 130, 246, 0.18), transparent 60%),
      radial-gradient(700px 400px at 90% 90%, rgba(56, 189, 248, 0.12), transparent 60%),
      var(--bg);
  }
  .auth-hero {
    padding: 56px 56px 40px;
    display: flex;
    flex-direction: column;
    justify-content: center;
    gap: 24px;
    border-right: 1px solid var(--border);
  }
  .auth-hero h1 { font-size: 38px; line-height: 1.15; letter-spacing: -0.03em; margin: 0; font-weight: 800; }
  .auth-hero h1 span { color: var(--accent); }
  .auth-hero p { margin: 0; max-width: 480px; font-size: 14.5px; }
  .auth-feature { display: flex; gap: 12px; align-items: flex-start; max-width: 480px; }
  .auth-feature .ico {
    width: 34px; height: 34px; flex-shrink: 0;
    border-radius: 10px;
    background: var(--primary-soft);
    border: 1px solid rgba(59, 130, 246, 0.35);
    color: #93c5fd;
    display: flex; align-items: center; justify-content: center;
    font-weight: 800; font-size: 14px;
  }
  .auth-feature b { display: block; color: #fff; font-size: 14px; }
  .auth-feature span { color: var(--muted); font-size: 13px; }
  .auth-panel { display: flex; align-items: center; justify-content: center; padding: 28px 20px; }
  .auth-card {
    width: 100%;
    max-width: 430px;
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 18px;
    padding: 28px;
    box-shadow: 0 24px 60px rgba(0, 0, 0, 0.45);
  }
  .auth-mobile-brand { display: none; margin-bottom: 18px; }
  .auth-tabs {
    display: grid;
    grid-template-columns: 1fr 1fr;
    background: var(--surface-2);
    border-radius: 12px;
    padding: 4px;
    margin-bottom: 22px;
  }
  .auth-tabs button { border: none; background: transparent; padding: 9px 0; border-radius: 9px; color: var(--muted); }
  .auth-tabs button:hover { background: transparent; color: #fff; }
  .auth-tabs button.active { background: var(--primary); color: #fff; }
  .auth-card h2 { margin-bottom: 4px; }
  .auth-input {
    width: 100%;
    padding: 11px 13px;
    border-radius: 10px;
    border: 1px solid var(--border);
    background: var(--surface-2);
    color: var(--text);
    font: inherit;
  }
  .auth-input:focus { outline: 2px solid rgba(59, 130, 246, 0.35); border-color: var(--primary); }
  .pw-wrap { position: relative; }
  .pw-wrap .auth-input { padding-right: 70px; }
  .pw-toggle {
    position: absolute; right: 6px; top: 50%; transform: translateY(-50%);
    padding: 4px 9px; font-size: 12px; border-radius: 8px;
    background: transparent; border-color: transparent; color: var(--muted);
  }
  .pw-toggle:hover { color: #fff; background: var(--surface-3); border-color: transparent; }
  .auth-submit { width: 100%; padding: 11px; margin-top: 18px; font-size: 14px; }
  .auth-submit:disabled { opacity: 0.65; cursor: wait; }
  .auth-switch { text-align: center; margin-top: 16px; }
  .auth-switch a { cursor: pointer; font-weight: 600; }
  .hint { font-size: 12px; color: var(--muted); margin-top: 4px; }
  #auth-err .error-box, #auth-err .note { margin: 14px 0 0; }
  @media (max-width: 900px) {
    .auth-screen { grid-template-columns: 1fr; }
    .auth-hero { display: none; }
    .auth-mobile-brand { display: flex; }
  }

  .user-chip {
    display: inline-flex; align-items: center; gap: 8px;
    background: var(--surface); border: 1px solid var(--border);
    padding: 4px 12px 4px 4px; border-radius: 999px; font-size: 12.5px; font-weight: 600;
  }
  .user-chip .avatar {
    width: 26px; height: 26px; border-radius: 50%;
    background: linear-gradient(135deg, var(--primary), var(--accent));
    display: flex; align-items: center; justify-content: center;
    font-weight: 800; font-size: 12px; color: #fff;
  }
  #user-name { max-width: 140px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
</style>
</head>
<body>
<!-- ================= MÀN HÌNH ĐĂNG NHẬP / ĐĂNG KÝ ================= -->
<div class="auth-screen" id="hc-auth" hidden>
  <section class="auth-hero">
    <div class="brand"><span>hustly compass</span><span class="brand-sub">AI &amp; Readiness</span></div>
    <h1>Chọn đúng cuộc thi.<br><span>Chuẩn bị đúng cách.</span></h1>
    <p class="muted">Đăng nhập để xem gợi ý cuộc thi được cá nhân hóa, đánh giá mức sẵn sàng và nhận lộ trình chuẩn bị theo từng tiêu chí chấm điểm.</p>
    <div class="auth-feature"><div class="ico">1</div><div><b>AI Matches minh bạch</b><span>Điểm phù hợp có công thức và breakdown rõ ràng.</span></div></div>
    <div class="auth-feature"><div class="ico">2</div><div><b>Action Plan theo rubric</b><span>Biết thiếu kỹ năng nào và luyện bài tập nào.</span></div></div>
    <div class="auth-feature"><div class="ico">3</div><div><b>Hồ sơ riêng của bạn</b><span>Hồ sơ năng lực và checklist được lưu theo tài khoản.</span></div></div>
  </section>

  <section class="auth-panel">
    <div class="auth-card">
      <div class="brand auth-mobile-brand"><span>hustly compass</span><span class="brand-sub">AI &amp; Readiness</span></div>
      <div class="auth-tabs">
        <button type="button" id="tab-login" onclick="setAuthMode('login')">Đăng nhập</button>
        <button type="button" id="tab-register" onclick="setAuthMode('register')">Đăng ký</button>
      </div>
      <h2 id="auth-title"></h2>
      <p class="muted" id="auth-sub" style="margin:0 0 4px"></p>

      <form id="auth-form" onsubmit="submitAuth(event)" novalidate>
        <div id="f-name-wrap">
          <label for="a_name">Họ và tên</label>
          <input class="auth-input" id="a_name" type="text" autocomplete="name" maxlength="50" placeholder="Nguyễn Văn A">
        </div>
        <div>
          <label for="a_email">Email</label>
          <input class="auth-input" id="a_email" type="email" autocomplete="email" maxlength="120" placeholder="ban@example.com">
        </div>
        <div>
          <label for="a_pw">Mật khẩu</label>
          <div class="pw-wrap">
            <input class="auth-input" id="a_pw" type="password" autocomplete="current-password" maxlength="128" placeholder="Tối thiểu 6 ký tự">
            <button type="button" class="pw-toggle" id="pw-toggle" onclick="togglePw()">Hiện</button>
          </div>
        </div>
        <div id="f-pw2-wrap">
          <label for="a_pw2">Nhập lại mật khẩu</label>
          <input class="auth-input" id="a_pw2" type="password" autocomplete="new-password" maxlength="128" placeholder="Nhập lại mật khẩu">
        </div>
        <div id="auth-err"></div>
        <button type="submit" class="primary auth-submit" id="auth-btn"></button>
      </form>
      <div class="auth-switch muted" id="auth-switch"></div>
    </div>
  </section>
</div>

<!-- ================= GIAO DIỆN CHÍNH (chỉ hiện sau khi đăng nhập) ================= -->
<div id="app-shell" hidden>
<header class="topbar">
  <div class="topbar-inner">
    <div class="brand-wrap">
      <div class="brand">
        <span>hustly compass</span>
        <span class="brand-sub">AI &amp; Readiness</span>
      </div>
      <nav class="nav-tabs" id="tabs"></nav>
    </div>
    <div class="row">
      <div class="status-pill" id="be-status">
        <span class="dot" id="be-dot"></span>
        <span id="be-text">Đang kết nối backend...</span>
      </div>
      <button class="primary" onclick="switchTab('extract')">+ Trích xuất thể lệ</button>
      <div class="user-chip" title="Tài khoản đang đăng nhập"><span class="avatar" id="user-avatar">?</span><span id="user-name"></span></div>
      <button type="button" onclick="logout()">Đăng xuất</button>
    </div>
  </div>
</header>

<div class="wrap">
  <div class="search-row">
    <input class="search-input" id="global-search" type="text" placeholder="Tìm kiếm cuộc thi theo tên, tổ chức, lĩnh vực hoặc kỹ năng..." oninput="state.searchQuery=this.value;if(state.tab==='intel')renderView()">
    <button class="primary" onclick="if(state.tab!=='intel')switchTab('intel');else renderView()">Search</button>
  </div>

  <div class="layout-3col">
    <!-- Left Sidebar: Filters & Quick Persona -->
    <aside>
      <div class="panel">
        <div class="row between" style="margin-bottom:10px">
          <span class="panel-title" style="margin:0">Filters</span>
          <button type="button" style="padding:3px 9px;font-size:11.5px" onclick="resetFilters()">Clear all</button>
        </div>
        <div class="muted" style="margin-bottom:6px;font-weight:600">CATEGORIES</div>
        <div id="sidebar-categories"></div>
      </div>

      <div class="panel">
        <div class="panel-title">Persona nhanh</div>
        <div class="row">
          <button type="button" class="pill" style="padding:5px 10px;font-size:12px" onclick="loadPreset('Beginner')">Beginner</button>
          <button type="button" class="pill" style="padding:5px 10px;font-size:12px" onclick="loadPreset('Growth')">Growth</button>
          <button type="button" class="pill" style="padding:5px 10px;font-size:12px" onclick="loadPreset('Challenger')">Challenger</button>
        </div>
        <p class="muted" style="margin:10px 0 0">Chuyển nhanh hồ sơ mẫu để kiểm thử gợi ý &amp; độ phù hợp.</p>
      </div>
    </aside>

    <!-- Center Main View -->
    <main id="view">
      <div class="card">Đang tải dữ liệu từ backend...</div>
    </main>

    <!-- Right Sidebar: Trending Now & Upcoming Deadlines -->
    <aside id="right-sidebar"></aside>
  </div>
</div>

<footer>
  <div class="wrap" style="padding-top:0;padding-bottom:0" id="foot"></div>
</footer>

</div><!-- /app-shell -->

<div class="toast" id="toast"></div>

<script>
const API = window.location.protocol === "file:" ? "http://127.0.0.1:8000" : "";
const TOKEN_KEY = "hustly_compass_token";
const $ = id => document.getElementById(id);
function getToken() { try { return localStorage.getItem(TOKEN_KEY) || ""; } catch (_) { return ""; } }
function setToken(t) { try { localStorage.setItem(TOKEN_KEY, t); } catch (_) {} }
function clearToken() { try { localStorage.removeItem(TOKEN_KEY); } catch (_) {} }
let SKILLS = ["Python","Data Analysis","Market Research","Finance","Strategy","Presentation","UI/UX","Marketing"];
let FIELDS = ["AI & Tech","Business Case","Startup","Marketing","Data","Design"];
let LEVELS = ["Chưa biết","Cơ bản","Khá","Thành thạo"];
const GOAL_LABELS = { start: "Bắt đầu", grow: "Phát triển", challenge: "Thử thách" };
const EXP_LABELS = ["", "Cơ bản", "Trung bình", "Cao"];

const TABS = [
  ["intel", "Competitions"],
  ["match", "AI Matches"],
  ["plan", "Action Plan"],
  ["extract", "Rule Extractor"],
  ["profile", "My Profile"]
];

const SAMPLE_RULE = `Business Case Challenge 2027
Đối tượng: sinh viên đại học toàn quốc
Mỗi đội gồm 3–4 thành viên
Hạn đăng ký: 25/01/2027
Giải Nhất: 10 triệu đồng
Tiêu chí chấm điểm:
- Phân tích vấn đề: 25%
- Nghiên cứu thị trường: 20%
- Khuyến nghị chiến lược: 25%
- Tính khả thi tài chính: 15%
- Thuyết trình: 15%`;

let state = {
  tab: "intel",
  profile: null,
  competitions: [],
  filterField: "",
  searchQuery: "",
  cmpA: 1,
  cmpB: 3,
  selectedPlanId: null,
  extractText: SAMPLE_RULE,
  extractResult: null,
  user: null,
  events: {}
};

function esc(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function nd() {
  return '<span class="badge warn">Not disclosed</span>';
}

function showToast(msg) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.classList.add("show");
  clearTimeout(window._toastTimer);
  window._toastTimer = setTimeout(() => el.classList.remove("show"), 2600);
}

async function api(path, opts = {}) {
  const headers = { "Content-Type": "application/json", ...(opts.headers || {}) };
  const token = getToken();
  if (token) headers["Authorization"] = "Bearer " + token;

  let res;
  try {
    res = await fetch(API + path, { ...opts, headers });
  } catch (_) {
    throw new Error("Không kết nối được tới server. Hãy kiểm tra backend đang chạy.");
  }

  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const data = await res.json();
      detail = typeof data.detail === "string" ? data.detail : (data.detail ? JSON.stringify(data.detail) : JSON.stringify(data));
    } catch (_) {}
    const isLoginCall = path.startsWith("/api/auth/login") || path.startsWith("/api/auth/register");
    if (res.status === 401 && !isLoginCall) handleSessionExpired();
    throw new Error(detail);
  }
  return res.json();
}

async function trackEvent(name) {
  try {
    const res = await api(`/api/events/${encodeURIComponent(name)}`, { method: "POST" });
    state.events = res.events || {};
    renderFooter();
  } catch (_) {}
}

async function refreshInfo() {
  try {
    const info = await api("/api/info");
    if (Array.isArray(info.skills) && info.skills.length) SKILLS = info.skills;
    if (Array.isArray(info.fields) && info.fields.length) FIELDS = info.fields;
    if (Array.isArray(info.skill_levels) && info.skill_levels.length) LEVELS = info.skill_levels;
    state.events = info.events || {};
    document.getElementById("be-dot").classList.remove("err");
    document.getElementById("be-text").textContent = "Backend Connected";
    renderFooter();
  } catch (err) {
    document.getElementById("be-dot").classList.add("err");
    document.getElementById("be-text").textContent = "Backend Offline";
    throw err;
  }
}

function renderFooter() {
  const evText = Object.entries(state.events).map(([k, v]) => `${esc(k)}=${esc(v)}`).join(", ") || "none";
  document.getElementById("foot").innerHTML =
    `Hustly Compass UI • Dữ liệu cuộc thi và teammate là giả lập (synthetic) phục vụ kiểm chứng AI workflow. Sự kiện: ${evText}. ` +
    `• <a href="${API}/docs" target="_blank">Swagger API Docs</a>`;
}

function renderNav() {
  document.getElementById("tabs").innerHTML = TABS.map(([id, label]) =>
    `<button class="nav-btn ${id === state.tab ? "active" : ""}" onclick="switchTab('${id}')">${esc(label)}</button>`
  ).join("");
}

function renderSidebarCategories() {
  const counts = {};
  for (const c of state.competitions) {
    counts[c.f] = (counts[c.f] || 0) + 1;
  }
  const allItem = `
    <div class="filter-item ${!state.filterField ? "active" : ""}" onclick="selectField('')">
      <span>All Categories</span>
      <span class="count-pill">${state.competitions.length}</span>
    </div>`;
  const fieldItems = FIELDS.map(f => `
    <div class="filter-item ${state.filterField === f ? "active" : ""}" onclick="selectField('${esc(f)}')">
      <span>${esc(f)}</span>
      <span class="count-pill">${counts[f] || 0}</span>
    </div>`).join("");
  document.getElementById("sidebar-categories").innerHTML = allItem + fieldItems;
}

function renderRightSidebar() {
  const sortedByDeadline = [...state.competitions]
    .filter(c => c.days_left >= 0)
    .sort((a, b) => a.days_left - b.days_left)
    .slice(0, 4);

  const trending = [...state.competitions].slice(0, 4);

  document.getElementById("right-sidebar").innerHTML = `
    <div class="panel">
      <div class="panel-title">Trending Now</div>
      ${trending.map(c => {
        const reg = c.stats_summary?.registered;
        return `
          <div class="side-item" style="cursor:pointer" onclick="openPlan(${c.id})">
            <div class="row" style="gap:9px;flex-wrap:nowrap">
              <div class="side-avatar">${esc(c.n.slice(0, 2).toUpperCase())}</div>
              <div>
                <div style="font-weight:600;color:#fff">${esc(c.n)}</div>
                <div class="muted">${reg != null ? reg + " regs" : "Not disclosed"} • ${esc(c.f)}</div>
              </div>
            </div>
          </div>`;
      }).join("")}
    </div>

    <div class="panel">
      <div class="panel-title">Upcoming Deadlines</div>
      ${sortedByDeadline.length ? sortedByDeadline.map(c => `
        <div class="side-item" style="cursor:pointer" onclick="openPlan(${c.id})">
          <div>
            <div style="font-weight:600;color:#fff">${esc(c.n)}</div>
            <div class="muted">Closes ${esc(c.d)}</div>
          </div>
          <span class="badge warn">${c.days_left}d left</span>
        </div>
      `).join("") : '<div class="muted">Không có cuộc thi sắp hết hạn.</div>'}
    </div>
  `;
}

async function selectField(f) {
  state.filterField = f;
  renderSidebarCategories();
  if (state.tab !== "intel") {
    await switchTab("intel");
  } else {
    await renderView();
  }
}

async function resetFilters() {
  state.filterField = "";
  state.searchQuery = "";
  const inp = document.getElementById("global-search");
  if (inp) inp.value = "";
  renderSidebarCategories();
  await renderView();
}

async function switchTab(tab) {
  state.tab = tab;
  renderNav();
  await renderView();
  window.scrollTo({ top: 0, behavior: "smooth" });
}

async function renderView() {
  const el = document.getElementById("view");
  try {
    if (!state.competitions.length) {
      state.competitions = await api("/api/competitions");
    }
    renderSidebarCategories();
    renderRightSidebar();

    if (state.tab === "profile") {
      state.profile = await api("/api/profile");
      renderProfile(el);
    } else if (state.tab === "intel") {
      state.competitions = await api("/api/competitions");
      const baseList = await api(state.filterField ? `/api/competitions?field=${encodeURIComponent(state.filterField)}` : "/api/competitions");
      const q = (state.searchQuery || "").trim().toLowerCase();
      const filtered = q
        ? baseList.filter(c =>
            c.n.toLowerCase().includes(q) ||
            c.o.toLowerCase().includes(q) ||
            c.f.toLowerCase().includes(q) ||
            Object.keys(c.r || {}).some(k => k.toLowerCase().includes(q))
          )
        : baseList;
      const ids = state.competitions.map(c => c.id);
      if (!ids.includes(Number(state.cmpA))) state.cmpA = ids[0];
      if (!ids.includes(Number(state.cmpB))) state.cmpB = ids[1] ?? ids[0];
      const cmp = ids.length ? await api(`/api/competitions/compare?id_a=${state.cmpA}&id_b=${state.cmpB}`) : null;
      renderIntel(el, filtered, cmp);
    } else if (state.tab === "match") {
      const data = await api("/api/matches");
      renderMatch(el, data);
    } else if (state.tab === "plan") {
      state.competitions = await api("/api/competitions");
      const active = state.competitions.filter(c => c.days_left >= 0);
      const validIds = state.competitions.map(c => c.id);
      let id = Number(state.selectedPlanId);
      if (!id || !validIds.includes(id)) {
        id = active.length ? active[0].id : validIds[0];
      }
      state.selectedPlanId = id;
      const plan = id ? await api(`/api/plan/${id}`) : null;
      renderPlan(el, active, plan);
    } else if (state.tab === "extract") {
      renderExtract(el);
    }
    renderSidebarCategories();
    renderRightSidebar();
    refreshInfo().catch(() => {});
  } catch (err) {
    el.innerHTML = `
      <div class="error-box">
        <b>Không tải được dữ liệu từ backend:</b> ${esc(err.message)}<br>
        Hãy chạy <code>python studentobject-v2.py</code> và mở đúng địa chỉ server.
      </div>
      <button class="primary" onclick="renderView()">Thử lại</button>
    `;
  }
}

function statRows(st) {
  if (!st || !st.has_data) return `<p class="muted">${nd()} Chưa có dữ liệu mùa trước.</p>`;
  const adv = st.advancement_rate_pct == null ? nd() : `${st.advancement_rate_pct}% (${st.adv}/${st.valid})`;
  const ratio = st.applicant_to_selected_ratio == null ? nd() : `${st.applicant_to_selected_ratio.toFixed(1)} : 1`;
  const trend = st.trend_pct == null ? nd() : `${st.trend_pct > 0 ? "+" : ""}${st.trend_pct}% vs ${st.compared_to_season}`;
  return `<table>
    <tr><th>Quy mô (${st.season})</th><td>${st.registered ?? nd()}</td></tr>
    <tr><th>Tỷ lệ tiến vòng</th><td>${adv}</td></tr>
    <tr><th>Hồ sơ / suất chọn</th><td>${ratio}</td></tr>
    <tr><th>Xu hướng</th><td>${trend}</td></tr>
  </table>`;
}

function renderIntel(el, list, cmp) {
  const opts = v => state.competitions.map(c =>
    `<option value="${c.id}" ${Number(c.id) === Number(v) ? "selected" : ""}>${esc(c.n)}</option>`
  ).join("");
  const cmpHtml = cmp ? `
    <div class="card">
      <h3>So sánh hai cuộc thi</h3>
      <div class="grid-2" style="margin-bottom:10px">
        <select onchange="state.cmpA=Number(this.value);renderView()">${opts(state.cmpA)}</select>
        <select onchange="state.cmpB=Number(this.value);renderView()">${opts(state.cmpB)}</select>
      </div>
      <div class="tw">
        <table>
          <tr><th>Tiêu chí</th><th>${esc(cmp.a.n)}</th><th>${esc(cmp.b.n)}</th></tr>
          <tr><th>Lĩnh vực</th><td>${esc(cmp.a.f)}</td><td>${esc(cmp.b.f)}</td></tr>
          <tr><th>Quy mô đăng ký</th><td>${cmp.a.stats_summary?.registered ?? nd()}</td><td>${cmp.b.stats_summary?.registered ?? nd()}</td></tr>
          <tr><th>Tỷ lệ tiến vòng</th><td>${cmp.a.stats_summary?.advancement_rate_pct != null ? cmp.a.stats_summary.advancement_rate_pct + "%" : nd()}</td><td>${cmp.b.stats_summary?.advancement_rate_pct != null ? cmp.b.stats_summary.advancement_rate_pct + "%" : nd()}</td></tr>
          <tr><th>Yêu cầu kinh nghiệm</th><td>${EXP_LABELS[cmp.a.lv] || cmp.a.lv}</td><td>${EXP_LABELS[cmp.b.lv] || cmp.b.lv}</td></tr>
          <tr><th>Quy mô đội</th><td>${cmp.a.t[0]}–${cmp.a.t[1]}</td><td>${cmp.b.t[0]}–${cmp.b.t[1]}</td></tr>
          <tr><th>Hạn đăng ký</th><td>${esc(cmp.a.d)}</td><td>${esc(cmp.b.d)}</td></tr>
        </table>
      </div>
    </div>` : "";

  el.innerHTML = `
    <div class="row between" style="margin-bottom:8px">
      <div>
        <h2>Competitions Intelligence</h2>
        <div class="muted">Showing ${list.length} of ${state.competitions.length} competitions</div>
      </div>
      <button class="primary" onclick="switchTab('match')">Xem AI Matches</button>
    </div>
    <div class="note">Tỷ lệ tiến vòng ≠ xác suất thắng cá nhân. Dữ liệu chưa công bố hiển thị <b>Not disclosed</b>, không tự suy đoán.</div>
    ${list.map(c => {
      const isOpen = c.days_left >= 0;
      return `
        <div class="comp-card">
          <div class="row" style="align-items:flex-start;gap:14px">
            <div class="comp-thumb">${esc(c.n.slice(0, 2).toUpperCase())}</div>
            <div class="comp-body">
              <div class="row between" style="margin-bottom:4px">
                <h3 class="comp-title">${esc(c.n)}</h3>
                <span class="badge ${isOpen ? "ok" : "danger"}">${isOpen ? "Open" : "Closed"}</span>
              </div>
              <div class="muted" style="margin-bottom:8px">${esc(c.o)} • Nguồn: ${esc(c.src)}</div>
              <div class="row" style="margin-bottom:10px">
                <span class="badge ${isOpen ? "ok" : "danger"}">${isOpen ? "Còn " + c.days_left + " ngày" : "Đã hết hạn"}</span>
                <span class="badge blue">${esc(c.f)}</span>
                <span class="badge cyan">Team ${c.t[0]}–${c.t[1]}</span>
                <span class="badge">${EXP_LABELS[c.lv] || "Lv " + c.lv}</span>
                <span class="badge">~${c.hr}h</span>
              </div>
              ${statRows(c.stats_summary)}
              <div class="row between" style="margin-top:12px">
                <span class="muted">Rubric: ${Object.entries(c.r).map(([k, w]) => `${esc(k)} ${w}%`).join(" • ")}</span>
                <button class="primary" onclick="openPlan(${c.id})">Lập kế hoạch</button>
              </div>
            </div>
          </div>
        </div>`;
    }).join("") || '<div class="card muted">Không tìm thấy cuộc thi khớp bộ lọc.</div>'}
    ${cmpHtml}
  `;
}

function renderMatch(el, data) {
  const titles = {
    Starter: "Starter – Phù hợp để bắt đầu",
    "Best-fit": "Best-fit – Cân bằng nhất hiện tại",
    Stretch: "Stretch – Thử thách nâng cấp"
  };
  const order = Object.keys(data.portfolio || {});
  const card = r => {
    const iPct = Math.round(r.interest * 100);
    const sPct = Math.round(r.skill * 100);
    const rdPct = Math.round(r.ready * 100);
    return `
      <div class="card">
        <div class="row between" style="margin-bottom:6px">
          <h3 style="margin:0">${esc(r.competition.n)}</h3>
          <span class="badge blue">${r.overall_pct}% match</span>
        </div>
        <div class="row" style="margin-bottom:10px">
          <span class="badge cyan">${esc(r.category)}</span>
          ${r.selectivity ? `<span class="badge warn">${esc(r.selectivity)}</span>` : `<span class="muted">Selectivity:</span> ${nd()}`}
        </div>
        <table>
          <tr><th style="width:120px">Interest (25%)</th><td><div class="bar"><i style="width:${iPct}%"></i></div></td><td style="width:48px">${iPct}%</td></tr>
          <tr><th>Skill (40%)</th><td><div class="bar"><i style="width:${sPct}%"></i></div></td><td>${sPct}%</td></tr>
          <tr><th>Readiness (35%)</th><td><div class="bar"><i style="width:${rdPct}%"></i></div></td><td>${rdPct}%</td></tr>
        </table>
        <ul class="muted" style="padding-left:18px;margin:10px 0 12px">${r.why.map(w => `<li>${esc(w)}</li>`).join("")}</ul>
        <div class="muted" style="margin-bottom:10px">Công thức: <code>${esc(r.score_breakdown?.formula || "")}</code></div>
        <button class="primary" onclick="openPlan(${r.competition.id})">Xem Action Plan</button>
      </div>
    `;
  };

  el.innerHTML = `
    <h2>AI Recommendation Portfolio</h2>
    <p class="muted" style="margin-top:0">Mục tiêu hiện tại ưu tiên nhóm <b>${esc(data.priority_group)}</b> sau khi lọc điều kiện tham gia.</p>
    ${order.map(cat => `
      <h3 style="margin-top:16px">${esc(titles[cat] || cat)}</h3>
      <div class="grid-2">
        ${(data.portfolio[cat] || []).map(card).join("") || '<div class="card muted">Chưa có cuộc thi phù hợp trong nhóm này.</div>'}
      </div>
    `).join("")}
    <h3 style="margin-top:16px">Chưa đủ điều kiện (Ineligible)</h3>
    ${(data.ineligible || []).length
      ? data.ineligible.map(r => `
          <div class="card">
            <b>${esc(r.competition.n)}</b>
            <ul class="muted" style="margin:6px 0 0;padding-left:18px">
              ${r.eligibility.filter(x => !x.ok).map(x => `<li>${esc(x.text)}</li>`).join("")}
            </ul>
          </div>`).join("")
      : '<div class="card muted">Tất cả cuộc thi đều đạt điều kiện cơ bản.</div>'}
  `;
}

function renderPlan(el, activeComps, plan) {
  if (!plan) {
    el.innerHTML = `<h2>Action Plan</h2><div class="card muted">Chưa có cuộc thi nào để lập kế hoạch.</div>`;
    return;
  }
  const ev = plan.evaluation;
  const c = ev.competition;
  const pctDone = plan.checklist.length ? Math.round((plan.checklist_done / plan.checklist.length) * 100) : 0;

  el.innerHTML = `
    <h2>Action Plan &amp; Rubric Readiness</h2>
    <label for="plan_select">Chọn cuộc thi</label>
    <select id="plan_select" style="max-width:460px;margin-bottom:14px" onchange="openPlan(Number(this.value))">
      ${state.competitions.map(item =>
        `<option value="${item.id}" ${item.id === c.id ? "selected" : ""}>${esc(item.n)} (${item.days_left < 0 ? "Đã hết hạn" : "còn " + item.days_left + " ngày"})</option>`
      ).join("")}
    </select>
    ${!ev.pass ? `<div class="note">Chưa đủ điều kiện: ${ev.eligibility.filter(x => !x.ok).map(x => esc(x.text)).join("; ")}.</div>` : ""}
    <div class="grid-2">
      <div class="card">
        <h3>Rubric-to-Readiness</h3>
        <div class="tw">
          <table>
            <tr><th>Tiêu chí</th><th>Trọng số</th><th>Hiện tại</th><th>Mục tiêu</th><th>Trạng thái</th></tr>
            ${ev.gaps.map(g => `
              <tr>
                <td>
                  <div style="font-weight:600">${esc(g.skill)}</div>
                  ${g.exercise ? `<div class="muted" style="font-size:11.5px">Bài tập: ${esc(g.exercise)}</div>` : ""}
                </td>
                <td>${g.weight}%</td>
                <td>${esc(LEVELS[g.have] || g.have)}</td>
                <td>${esc(LEVELS[g.need] || g.need)}</td>
                <td>${g.gap ? `<span class="badge ${g.gap > 1 ? "danger" : "warn"}">Gap +${g.gap}</span>` : '<span class="badge ok">Đạt</span>'}</td>
              </tr>
            `).join("")}
          </table>
        </div>
      </div>
      <div class="card">
        <h3>Lộ trình ${plan.total_days} ngày</h3>
        ${plan.phases.map(p => `
          <div class="phase">
            <b>Ngày ${p.start_day}–${p.end_day}: ${esc(p.phase)}</b>
            <div class="muted">${esc(p.description)}</div>
          </div>
        `).join("")}
      </div>
    </div>

    <div class="card">
      <h3>Checklist (${plan.checklist_done}/${plan.checklist.length})</h3>
      <div class="bar" style="margin-bottom:10px"><i style="width:${pctDone}%"></i></div>
      <ul class="ck">
        ${plan.checklist.map(item => `
          <li>
            <label style="display:flex;gap:10px;align-items:flex-start;margin:0;font-weight:400;cursor:pointer">
              <input type="checkbox" ${item.done ? "checked" : ""} onchange="toggleChecklist(${c.id}, ${item.index}, this.checked)">
              <span>${esc(item.text)}</span>
            </label>
          </li>
        `).join("")}
      </ul>
    </div>

    <div class="card">
      <h3>Gợi ý Teammate bù Gap</h3>
      <div class="row" style="margin-bottom:12px">
        ${plan.teammate_suggestions.map(t =>
          `<div class="badge blue" style="padding:6px 12px">${esc(t.name)} • bù gap: ${esc((t.covers_gaps || []).join(", ") || "bổ trợ chung")}</div>`
        ).join("")}
      </div>
      <div class="row">
        <button class="primary" onclick="trackEvent('open_teammate');window.open('https://www.hustlyspace.com/','_blank')">Mở Hustlyspace</button>
        <button onclick="trackEvent('register_intent');showToast('Đã lưu ý định đăng ký')">Lưu ý định đăng ký</button>
      </div>
    </div>
  `;
}

async function openPlan(id) {
  state.selectedPlanId = id;
  await switchTab("plan");
}

async function toggleChecklist(competition_id, item_index, done) {
  try {
    await api("/api/plan/checklist", {
      method: "POST",
      body: JSON.stringify({ competition_id, item_index, done })
    });
    await renderView();
  } catch (err) {
    showToast("Lỗi cập nhật checklist: " + err.message);
  }
}

function renderExtract(el) {
  const o = state.extractResult;
  const infoRow = (label, field, fmt) => `
    <tr>
      <th style="width:150px">${label}</th>
      <td>${field ? fmt(field) : nd()}</td>
      <td class="muted" style="width:80px">${field ? "dòng " + field.src : ""}</td>
    </tr>`;

  el.innerHTML = `
    <h2>Rule Extractor (Trích xuất thể lệ)</h2>
    <p class="muted" style="margin-top:0">Dán thể lệ cuộc thi để trích xuất có bằng chứng (số dòng nguồn + cảnh báo thiếu/lệch trọng số).</p>
    <div class="card">
      <textarea id="ex_text" oninput="state.extractText=this.value">${esc(state.extractText)}</textarea>
      <div class="grid-2" style="margin-top:12px">
        <div>
          <label for="ex_field" style="margin-top:0">Lĩnh vực</label>
          <select id="ex_field">
            ${FIELDS.map(f => `<option value="${esc(f)}" ${f === "Business Case" ? "selected" : ""}>${esc(f)}</option>`).join("")}
          </select>
        </div>
        <div>
          <label for="ex_level" style="margin-top:0">Độ khó</label>
          <select id="ex_level">
            <option value="1">1 – Cơ bản</option>
            <option value="2" selected>2 – Trung bình</option>
            <option value="3">3 – Cao</option>
          </select>
        </div>
      </div>
      <label for="ex_hrs">Giờ chuẩn bị ước tính</label>
      <input id="ex_hrs" type="number" min="1" value="30" style="max-width:220px">
      <div class="row" style="margin-top:14px">
        <button class="primary" onclick="runExtract()">Trích xuất &amp; Kiểm chứng</button>
        <button onclick="addExtracted()">Thêm vào danh sách cuộc thi</button>
      </div>
      <div id="ex_err"></div>
    </div>
    ${o ? `
      <div class="card tw">
        <h3>Kết quả trích xuất</h3>
        ${(o.warnings && o.warnings.length) ? `<div class="note"><b>Cảnh báo kiểm chứng:</b><ul style="margin:4px 0 0;padding-left:18px">${o.warnings.map(w => `<li>${esc(w)}</li>`).join("")}</ul></div>` : ""}
        <table>
          ${infoRow("Tên cuộc thi", o.name, x => esc(x.value))}
          ${infoRow("Hạn đăng ký", o.deadline, x => esc(x.value))}
          ${infoRow("Quy mô đội", o.team, x => x.value.join("–") + " người")}
          ${infoRow("Đối tượng", o.audience, x => esc(x.value.join("/")))}
          ${infoRow("Giải thưởng", o.prize, x => esc(x.value))}
        </table>
        <h3 style="margin-top:14px">Rubric (${o.rubric.length} tiêu chí, tổng ${o.rubric_weight_sum}%)</h3>
        <table>
          <tr><th>Tiêu chí</th><th>Trọng số</th><th>Kỹ năng map</th><th>Nguồn</th></tr>
          ${o.rubric.map(r => `
            <tr>
              <td>${esc(r.criterion)}</td>
              <td>${r.weight}%</td>
              <td>${r.mapped_skill ? `<span class="badge blue">${esc(r.mapped_skill)}</span>` : '<span class="badge warn">Chưa map kỹ năng</span>'}</td>
              <td class="muted">dòng ${r.src}</td>
            </tr>
          `).join("")}
        </table>
      </div>
    ` : ""}
  `;
}

async function runExtract() {
  state.extractText = document.getElementById("ex_text").value;
  try {
    state.extractResult = await api("/api/extract", {
      method: "POST",
      body: JSON.stringify({ text: state.extractText })
    });
    renderExtract(document.getElementById("view"));
    showToast("Đã trích xuất thể lệ");
  } catch (err) {
    document.getElementById("ex_err").innerHTML = `<div class="error-box">${esc(err.message)}</div>`;
  }
}

async function addExtracted() {
  state.extractText = document.getElementById("ex_text").value;
  const payload = {
    text: state.extractText,
    field: document.getElementById("ex_field").value,
    level: Number(document.getElementById("ex_level").value),
    estimated_hours: Number(document.getElementById("ex_hrs").value) || 30
  };
  try {
    const res = await api("/api/extract/add", {
      method: "POST",
      body: JSON.stringify(payload)
    });
    state.extractResult = res.extracted;
    state.selectedPlanId = res.competition.id;
    showToast("Đã thêm cuộc thi mới vào danh sách");
    await switchTab("plan");
  } catch (err) {
    document.getElementById("ex_err").innerHTML = `<div class="error-box"><b>Không thể thêm:</b> ${esc(err.message)}</div>`;
  }
}

function renderProfile(el) {
  const p = state.profile;
  el.innerHTML = `
    <h2>Hồ sơ năng lực (Profile)</h2>
    <div class="grid-2">
      <div class="card">
        <h3>Bối cảnh</h3>
        <label for="p_year">Đối tượng</label>
        <select id="p_year">
          ${[["HS","Học sinh"],["Uni","Sinh viên"],["Pro","Đã đi làm"]].map(([v,t]) =>
            `<option value="${v}" ${p.year === v ? "selected" : ""}>${t}</option>`
          ).join("")}
        </select>

        <label>Lĩnh vực quan tâm</label>
        <div class="row" id="p_fields">
          ${FIELDS.map(f => {
            const on = (p.interests || []).includes(f);
            return `<button type="button" class="pill ${on ? "active" : ""}" data-f="${esc(f)}" onclick="this.classList.toggle('active')">${esc(f)}</button>`;
          }).join("")}
        </div>

        <label for="p_exp">Số cuộc thi đã tham gia: <b id="v_exp">${p.exp}</b></label>
        <input id="p_exp" type="range" min="0" max="8" value="${p.exp}" oninput="document.getElementById('v_exp').textContent=this.value">

        <label>Mục tiêu</label>
        <div class="row" id="p_goal_group">
          ${Object.entries(GOAL_LABELS).map(([val, label]) =>
            `<button type="button" class="pill ${p.goal === val ? "active" : ""}" data-g="${val}" onclick="selectGoal('${val}')">${label}</button>`
          ).join("")}
        </div>
        <input type="hidden" id="p_goal" value="${esc(p.goal)}">

        <label for="p_hrs">Giờ chuẩn bị mỗi tuần: <b id="v_hrs">${p.hrs}</b>h</label>
        <input id="p_hrs" type="range" min="1" max="30" value="${p.hrs}" oninput="document.getElementById('v_hrs').textContent=this.value">

        <label for="p_team">Hình thức thi</label>
        <select id="p_team">
          <option value="team" ${p.team === "team" ? "selected" : ""}>Thi theo đội / tìm teammate</option>
          <option value="solo" ${p.team === "solo" ? "selected" : ""}>Chỉ thi cá nhân</option>
        </select>
      </div>

      <div class="card">
        <h3>Kỹ năng (self-reported)</h3>
        ${SKILLS.map(k => {
          const lv = (p.skills && p.skills[k]) || 0;
          const sid = k.replace(/\W/g, "");
          return `<div class="sk-row">
            <span>${esc(k)}</span>
            <input type="range" min="0" max="3" value="${lv}" data-skill="${esc(k)}" oninput="document.getElementById('sk_${sid}').textContent=LEVELS[this.value]">
            <span class="muted" id="sk_${sid}">${esc(LEVELS[lv] || LEVELS[0])}</span>
          </div>`;
        }).join("")}
      </div>
    </div>
    <div class="row">
      <button class="primary" onclick="saveProfile(true)">Lưu &amp; Xem AI Matches</button>
      <button onclick="saveProfile(false)">Chỉ lưu hồ sơ</button>
    </div>
  `;
}

function selectGoal(goal) {
  document.getElementById("p_goal").value = goal;
  document.querySelectorAll("#p_goal_group button").forEach(btn => {
    btn.classList.toggle("active", btn.dataset.g === goal);
  });
}

async function loadPreset(name) {
  try {
    state.profile = await api(`/api/profile/preset/${encodeURIComponent(name)}`, { method: "POST" });
    if (state.tab === "profile") renderProfile(document.getElementById("view"));
    else await renderView();
    showToast(`Đã nạp persona ${name}`);
  } catch (err) {
    showToast("Lỗi: " + err.message);
  }
}

async function saveProfile(goMatch) {
  const interests = [...document.querySelectorAll("#p_fields button.active")].map(b => b.dataset.f);
  const skills = {};
  document.querySelectorAll("[data-skill]").forEach(inp => {
    skills[inp.dataset.skill] = Number(inp.value);
  });
  const payload = {
    year: document.getElementById("p_year").value,
    interests,
    skills,
    exp: Number(document.getElementById("p_exp").value),
    goal: document.getElementById("p_goal").value,
    hrs: Number(document.getElementById("p_hrs").value),
    team: document.getElementById("p_team").value
  };
  try {
    state.profile = await api("/api/profile", { method: "PUT", body: JSON.stringify(payload) });
    showToast("Đã lưu hồ sơ vào backend");
    if (goMatch) await switchTab("match");
  } catch (err) {
    showToast("Lỗi lưu hồ sơ: " + err.message);
  }
}

/* ======================= AUTH (đăng nhập / đăng ký) ======================= */
let authMode = "login";
let authBusy = false;

function setAuthMode(mode, message) {
  authMode = mode;
  const reg = mode === "register";
  $("tab-login").classList.toggle("active", !reg);
  $("tab-register").classList.toggle("active", reg);
  $("f-name-wrap").hidden = !reg;
  $("f-pw2-wrap").hidden = !reg;
  $("auth-title").textContent = reg ? "Tạo tài khoản mới" : "Chào mừng quay lại";
  $("auth-sub").textContent = reg
    ? "Đăng ký miễn phí để nhận gợi ý cuộc thi phù hợp với bạn."
    : "Đăng nhập để vào Hustly Compass.";
  $("a_pw").autocomplete = reg ? "new-password" : "current-password";
  $("auth-switch").innerHTML = reg
    ? 'Đã có tài khoản? <a onclick="setAuthMode(\'login\')">Đăng nhập</a>'
    : 'Chưa có tài khoản? <a onclick="setAuthMode(\'register\')">Đăng ký ngay</a>';
  refreshAuthButton();
  $("auth-err").innerHTML = message ? `<div class="note">${esc(message)}</div>` : "";
}

function refreshAuthButton() {
  const btn = $("auth-btn");
  btn.disabled = authBusy;
  btn.textContent = authBusy ? "Đang xử lý..." : (authMode === "register" ? "Tạo tài khoản" : "Đăng nhập");
}

function showAuthError(msg) {
  $("auth-err").innerHTML = `<div class="error-box">${esc(msg)}</div>`;
}

function togglePw() {
  const input = $("a_pw");
  const show = input.type === "password";
  input.type = show ? "text" : "password";
  $("a_pw2").type = show ? "text" : "password";
  $("pw-toggle").textContent = show ? "Ẩn" : "Hiện";
}

function showAuth(mode, message) {
  $("app-shell").hidden = true;
  $("hc-auth").hidden = false;
  setAuthMode(mode || "login", message);
  setTimeout(() => { const el = $("a_email"); if (el) el.focus(); }, 50);
}

function resetClientState() {
  state.tab = "intel";
  state.profile = null;
  state.competitions = [];
  state.filterField = "";
  state.searchQuery = "";
  state.cmpA = 1;
  state.cmpB = 3;
  state.selectedPlanId = null;
  state.extractText = SAMPLE_RULE;
  state.extractResult = null;
  state.user = null;
  const s = $("global-search");
  if (s) s.value = "";
}

function handleSessionExpired() {
  clearToken();
  if ($("app-shell").hidden) return;
  resetClientState();
  showAuth("login", "Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.");
}

async function submitAuth(ev) {
  ev.preventDefault();
  if (authBusy) return;
  const reg = authMode === "register";
  const name = $("a_name").value.trim();
  const email = $("a_email").value.trim();
  const pw = $("a_pw").value;
  const pw2 = $("a_pw2").value;

  let err = "";
  if (reg && name.length < 2) err = "Vui lòng nhập họ tên (tối thiểu 2 ký tự).";
  else if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) err = "Email không hợp lệ.";
  else if (!pw) err = "Vui lòng nhập mật khẩu.";
  else if (reg && pw.length < 6) err = "Mật khẩu cần tối thiểu 6 ký tự.";
  else if (reg && pw !== pw2) err = "Mật khẩu nhập lại không khớp.";
  if (err) { showAuthError(err); return; }

  authBusy = true;
  refreshAuthButton();
  $("auth-err").innerHTML = "";
  try {
    const res = await api(reg ? "/api/auth/register" : "/api/auth/login", {
      method: "POST",
      body: JSON.stringify(reg ? { name, email, password: pw } : { email, password: pw })
    });
    setToken(res.token);
    $("a_pw").value = "";
    $("a_pw2").value = "";
    await enterApp(res.user, reg);
  } catch (e) {
    showAuthError(e.message);
  } finally {
    authBusy = false;
    refreshAuthButton();
  }
}

async function enterApp(user, isNew) {
  state.user = user;
  $("user-name").textContent = user.name;
  $("user-avatar").textContent = (user.name.trim().charAt(0) || "?").toUpperCase();
  $("hc-auth").hidden = true;
  $("app-shell").hidden = false;
  state.tab = isNew ? "profile" : "intel";
  renderNav();
  window.scrollTo(0, 0);
  showToast(isNew
    ? `Chào mừng ${user.name}! Hãy hoàn thiện hồ sơ để nhận gợi ý chính xác.`
    : `Xin chào, ${user.name}!`);
  refreshInfo().catch(() => {});
  await renderView();
}

async function logout() {
  try { await api("/api/auth/logout", { method: "POST" }); } catch (_) {}
  clearToken();
  resetClientState();
  showAuth("login");
  $("a_pw").value = "";
}

(async function init() {
  renderNav();
  setAuthMode("login");
  if (getToken()) {
    try {
      const me = await api("/api/auth/me");
      await enterApp(me.user, false);
      return;
    } catch (_) { /* token hỏng/hết hạn sẽ được api() tự xóa */ }
  }
  showAuth("login");
})();
</script>
</body>
</html>
"""


def load_frontend_html() -> str:
    for path in HTML_CANDIDATES:
        if path.exists():
            html = path.read_text(encoding="utf-8")
            # Chỉ dùng file HTML ngoài nếu nó đã có màn hình đăng nhập; nếu không dùng bản nhúng.
            if 'id="hc-auth"' in html:
                return html
    return EMBEDDED_HTML


# =============================================================================
# 6. KHỞI TẠO FASTAPI APP & ENDPOINTS
# =============================================================================

app = FastAPI(
    title="Hustly Compass API",
    description="Backend API & Web UI cho Hustly Compass – Competition Intelligence & Readiness",
    version="2.2.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
@app.get("/app", response_class=HTMLResponse, include_in_schema=False)
def web_ui():
    return HTMLResponse(content=load_frontend_html(), status_code=200)


@app.get("/api/info")
def api_info():
    return {
        "app": "Hustly Compass API",
        "version": "2.2.0",
        "docs": "/docs",
        "skills": SKILLS,
        "fields": FIELDS,
        "skill_levels": SKILL_LEVELS,
        "events": event_log,
    }


@app.post("/api/events/{event_name}")
def api_track_event(event_name: str):
    log_event(event_name)
    return {"events": event_log}


@app.post("/api/auth/register")
def auth_register(req: RegisterRequest):
    name = " ".join(req.name.split())
    email = req.email.strip().lower()
    if len(name) < 2 or len(name) > 50:
        raise HTTPException(status_code=400, detail="Họ tên cần từ 2 đến 50 ký tự.")
    if len(email) > 120 or not EMAIL_RE.match(email):
        raise HTTPException(status_code=400, detail="Email không hợp lệ.")
    if len(req.password) < 6:
        raise HTTPException(status_code=400, detail="Mật khẩu cần tối thiểu 6 ký tự.")
    if len(req.password) > 128:
        raise HTTPException(status_code=400, detail="Mật khẩu tối đa 128 ký tự.")

    with _store_lock:
        if email in users_db:
            raise HTTPException(status_code=409, detail="Email này đã được đăng ký. Hãy đăng nhập.")
        salt, pw_hash = _hash_password(req.password)
        rec = {
            "name": name,
            "email": email,
            "salt": salt,
            "pw_hash": pw_hash,
            "created_at": date.today().isoformat(),
            "profile": _dump(Profile()),
            "checklist": {},
        }
        users_db[email] = rec
        save_users()
        token = _create_session(email)
    log_event("register")
    return {"token": token, "user": _public_user(rec)}


@app.post("/api/auth/login")
def auth_login(req: LoginRequest):
    email = req.email.strip().lower()
    now = time.time()
    with _store_lock:
        fails, locked_until = failed_logins.get(email, (0, 0.0))
        if locked_until > now:
            raise HTTPException(
                status_code=429,
                detail=f"Nhập sai quá nhiều lần. Thử lại sau {int(locked_until - now) + 1} giây.",
            )
        rec = users_db.get(email)
        ok = rec is not None and _verify_password(req.password, rec["salt"], rec["pw_hash"])
        if not ok:
            fails += 1
            if fails >= MAX_FAILED_LOGINS:
                failed_logins[email] = (0, now + LOCKOUT_SECONDS)
            else:
                failed_logins[email] = (fails, 0.0)
            raise HTTPException(status_code=401, detail="Email hoặc mật khẩu không đúng.")
        failed_logins.pop(email, None)
        token = _create_session(email)
    log_event("login")
    return {"token": token, "user": _public_user(rec)}


@app.post("/api/auth/logout")
def auth_logout(authorization: Optional[str] = Header(default=None)):
    token = _extract_token(authorization)
    with _store_lock:
        sessions.pop(token, None)
    return {"ok": True}


@app.get("/api/auth/me")
def auth_me(user: dict = Depends(get_current_user)):
    return {"user": _public_user(user)}


@app.get("/api/profile")
def get_profile(user: dict = Depends(get_current_user)):
    return user_profile(user)


@app.put("/api/profile")
def update_profile(profile: Profile, user: dict = Depends(get_current_user)):
    if profile.year not in VALID_YEARS:
        raise HTTPException(status_code=400, detail="Giá trị year phải là HS, Uni hoặc Pro.")
    if profile.goal not in VALID_GOALS:
        raise HTTPException(status_code=400, detail="Giá trị goal phải là start, grow hoặc challenge.")
    if profile.team not in VALID_TEAMS:
        raise HTTPException(status_code=400, detail="Giá trị team phải là team hoặc solo.")

    clamped_skills = {k: max(0, min(int(v), 3)) for k, v in profile.skills.items() if k in SKILLS}
    filtered_interests = [f for f in profile.interests if f in FIELDS]
    new_profile = Profile(
        year=profile.year,
        interests=filtered_interests,
        skills=clamped_skills,
        exp=profile.exp,
        goal=profile.goal,
        hrs=profile.hrs,
        team=profile.team,
    )
    with _store_lock:
        user["profile"] = _dump(new_profile)
        save_users()
    log_event("update_profile")
    return new_profile


@app.post("/api/profile/preset/{preset_name}")
def apply_preset(preset_name: str, user: dict = Depends(get_current_user)):
    if preset_name not in PRESETS:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy preset: {preset_name}")
    new_profile = Profile(**PRESETS[preset_name])
    with _store_lock:
        user["profile"] = _dump(new_profile)
        save_users()
    log_event(f"preset_{preset_name}")
    return new_profile


@app.get("/api/competitions")
def list_competitions(field: Optional[str] = Query(default=None), _user: dict = Depends(get_current_user)):
    items = [c for c in competition_pool if not field or c["f"] == field]
    return [
        {
            **c,
            "days_left": _days_until(c["d"]),
            "stats_summary": format_competition_stats(c),
        }
        for c in items
    ]


@app.get("/api/competitions/compare")
def compare_competitions(id_a: int = 1, id_b: int = 3, _user: dict = Depends(get_current_user)):
    comp_a = next((c for c in competition_pool if c["id"] == id_a), None)
    comp_b = next((c for c in competition_pool if c["id"] == id_b), None)
    if not comp_a or not comp_b:
        raise HTTPException(status_code=404, detail="Không tìm thấy cuộc thi để so sánh")
    return {
        "a": {**comp_a, "stats_summary": format_competition_stats(comp_a)},
        "b": {**comp_b, "stats_summary": format_competition_stats(comp_b)},
    }


@app.get("/api/matches")
def get_matches(user: dict = Depends(get_current_user)):
    profile = user_profile(user)
    evals = [evaluate_competition(c, profile) for c in competition_pool]
    passed = [e for e in evals if e["pass"]]
    ineligible = [e for e in evals if not e["pass"]]

    goal_bias = {"start": "Starter", "grow": "Best-fit", "challenge": "Stretch"}.get(
        profile.goal, "Best-fit"
    )
    order = [goal_bias] + [x for x in ["Starter", "Best-fit", "Stretch"] if x != goal_bias]
    portfolio = {
        cat: sorted([e for e in passed if e["category"] == cat], key=lambda x: x["overall"], reverse=True)[:2]
        for cat in order
    }
    log_event("tab_match")
    return {
        "priority_group": goal_bias,
        "portfolio": portfolio,
        "ineligible": ineligible,
    }


@app.get("/api/plan/{competition_id}")
def get_plan(competition_id: int, user: dict = Depends(get_current_user)):
    comp = next((c for c in competition_pool if c["id"] == competition_id), None)
    if not comp:
        raise HTTPException(status_code=404, detail="Không tìm thấy cuộc thi")

    ev = evaluate_competition(comp, user_profile(user))
    user_checklist = user.get("checklist", {})
    total_days = max(ev["days_left"], 4)
    cuts = [0.2, 0.4, 0.25, 0.15]
    top_gaps = [g for g in ev["gaps"] if g["gap"] > 0][:3]

    raw_phases = [
        ("Hiểu đề", "Đọc thể lệ, rubric, deliverables; xác nhận eligibility."),
        (
            "Xây năng lực",
            ", ".join(g["skill"] for g in top_gaps) if top_gaps else "Củng cố kỹ năng đã có",
        ),
        (
            "Luyện tập",
            " ".join(SKILL_EXERCISES[g["skill"]] for g in top_gaps)
            if top_gaps
            else "Làm một case mô phỏng và nhận phản hồi theo rubric.",
        ),
        ("Hoàn thiện", "Chốt bài, luyện pitch, kiểm tra checklist nộp bài."),
    ]

    phases = []
    start = 1
    for idx, (title, desc) in enumerate(raw_phases):
        end = start + max(1, round(total_days * cuts[idx])) - 1 if idx < 3 else total_days
        phases.append({"phase": title, "start_day": start, "end_day": end, "description": desc})
        start = end + 1

    base_checklist = [
        "Đọc kỹ thể lệ và xác nhận điều kiện tham gia",
        f"Lưu cuộc thi và chốt hạn đăng ký ({comp['d']})",
        "Chuẩn bị deliverables theo tiêu chí chấm",
        *[f"Luyện {g['skill']}: {SKILL_EXERCISES[g['skill']]}" for g in top_gaps],
        "Tìm teammate bổ trợ (dùng tính năng có sẵn của Hustlyspace)",
        "Kiểm tra checklist và nộp trước hạn 1 ngày",
    ]
    checklist = [
        {"index": i, "text": text, "done": user_checklist.get(f"{comp['id']}_{i}", False)}
        for i, text in enumerate(base_checklist)
    ]

    teammate_recs = []
    for tm in TEAMMATES:
        matched_skills = [
            g["skill"] for g in top_gaps if tm["s"].get(g["skill"], 0) >= 2
        ]
        score = sum(tm["s"].get(g["skill"], 0) * g["weight"] for g in top_gaps)
        strong = [k for k, v in tm["s"].items() if v >= 2]
        teammate_recs.append({
            "name": tm["n"],
            "score": score,
            "strong_skills": strong,
            "covers_gaps": matched_skills,
        })
    teammate_recs.sort(key=lambda x: x["score"], reverse=True)

    log_event("tab_plan")
    return {
        "evaluation": ev,
        "total_days": total_days,
        "phases": phases,
        "checklist": checklist,
        "checklist_done": sum(1 for x in checklist if x["done"]),
        "teammate_suggestions": teammate_recs[:3],
    }


@app.post("/api/plan/checklist")
def toggle_checklist(req: ChecklistToggleRequest, user: dict = Depends(get_current_user)):
    key = f"{req.competition_id}_{req.item_index}"
    with _store_lock:
        user.setdefault("checklist", {})[key] = req.done
        save_users()
    log_event("checklist")
    return {"key": key, "done": req.done}


@app.post("/api/extract")
def api_extract(req: ExtractRequest, _user: dict = Depends(get_current_user)):
    log_event("extract")
    return extract_rules(req.text)


@app.post("/api/extract/add")
def api_extract_and_add(req: AddFromExtractRequest, _user: dict = Depends(get_current_user)):
    extracted = extract_rules(req.text)
    rubric_map: Dict[str, int] = {}
    for item in extracted["rubric"]:
        sk = item["mapped_skill"]
        if sk:
            rubric_map[sk] = rubric_map.get(sk, 0) + item["weight"]

    if not rubric_map:
        raise HTTPException(
            status_code=400,
            detail="Không map được tiêu chí chấm điểm nào sang kỹ năng chuẩn.",
        )

    safe_field = req.field if req.field in FIELDS else "Business Case"
    new_comp = {
        "id": 100 + len(competition_pool),
        "n": extracted.get("name", {}).get("value", "Cuộc thi mới"),
        "o": "Trích xuất từ thể lệ",
        "f": safe_field,
        "d": extracted.get("deadline", {}).get("value", _offset_date(30)),
        "t": extracted.get("team", {}).get("value", [1, 5]),
        "lv": req.level,
        "a": extracted.get("audience", {}).get("value", ["Uni"]),
        "hr": req.estimated_hours,
        "r": rubric_map,
        "st": [],
        "src": "Trích xuất từ thể lệ do người dùng dán",
    }
    competition_pool.append(new_comp)
    log_event("add_pool")
    return {"extracted": extracted, "competition": new_comp}


# =============================================================================
# 7. CHẠY SERVER TRỰC TIẾP & TỰ MỞ TRÌNH DUYỆT
# =============================================================================


def _find_free_port(host: str = "127.0.0.1", start_port: int = 8000, max_tries: int = 20) -> int:
    for p in range(start_port, start_port + max_tries):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind((host, p))
                return p
            except OSError:
                continue
    return start_port


def _open_browser_when_ready(host: str, port: int, url: str) -> None:
    for _ in range(40):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(0.25)
            if s.connect_ex((host, port)) == 0:
                webbrowser.open(url)
                return
        time.sleep(0.25)


if __name__ == "__main__":
    import uvicorn

    host = "127.0.0.1"
    port = _find_free_port(host, 8000)
    web_url = f"http://{host}:{port}/"
    docs_url = f"http://{host}:{port}/docs"

    print("=" * 60, flush=True)
    print(f"  Hustly Compass đang khởi chạy...", flush=True)
    print(f"  >>> Link Web:      {web_url}", flush=True)
    print(f"  >>> Link API Docs: {docs_url}", flush=True)
    print("=" * 60, flush=True)

    threading.Thread(
        target=_open_browser_when_ready,
        args=(host, port, web_url),
        daemon=True,
    ).start()

    uvicorn.run(app, host=host, port=port, log_level="info")