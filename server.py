import base64
import csv
import hashlib
import hmac
import io
import json
import os
import re
import secrets
import sqlite3
from datetime import datetime
from pathlib import Path

import google.generativeai as genai
import requests
import tornado.ioloop
import tornado.web
from dotenv import load_dotenv
from PIL import Image

BASE_DIR = Path(__file__).resolve().parent
WEB_DIR = BASE_DIR / "web"
LANDING_DIR = BASE_DIR / "landing"
DB_PATH = os.getenv("DB_PATH", str(BASE_DIR / "health_app.db"))
DAILY_AI_LIMIT = int(os.getenv("DAILY_AI_LIMIT", "25"))

load_dotenv(BASE_DIR / ".env")
API_KEY = os.getenv("GOOGLE_API_KEY")
if API_KEY:
    genai.configure(api_key=API_KEY)


def get_cookie_secret():
    env_secret = os.getenv("COOKIE_SECRET")
    if env_secret:
        return env_secret
    secret_file = BASE_DIR / ".cookie_secret"
    if secret_file.exists():
        val = secret_file.read_text(encoding="utf-8").strip()
        if val:
            return val
    generated = secrets.token_hex(32)
    try:
        secret_file.write_text(generated, encoding="utf-8")
    except OSError:
        pass
    return generated


# --- Password Hashing (PBKDF2-HMAC-SHA256, portable across macOS LibreSSL & Linux OpenSSL) ---
def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 200_000)
    return f"pbkdf2${salt}${dk.hex()}"


def verify_password(password: str, stored: str):
    """Returns (is_valid, needs_rehash)."""
    if not stored:
        return False, False
    if stored.startswith("pbkdf2$"):
        parts = stored.split("$")
        if len(parts) != 3:
            return False, False
        _, salt, expected_hex = parts
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 200_000)
        return hmac.compare_digest(dk.hex(), expected_hex), False
    # Legacy plaintext migration path
    return hmac.compare_digest(password, stored), True


# --- Database Setup ---
def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            username TEXT PRIMARY KEY,
            password TEXT,
            name TEXT,
            age INTEGER,
            weight INTEGER,
            sugar_goal INTEGER,
            common_allergies TEXT,
            custom_allergies TEXT
        )
        """
    )
    for stmt in (
        "ALTER TABLE users ADD COLUMN travel_mode INTEGER DEFAULT 0",
        "ALTER TABLE users ADD COLUMN travel_language TEXT DEFAULT 'Spanish'",
        "ALTER TABLE users ADD COLUMN fitness_profile TEXT DEFAULT 'Custom (Use Chat)'",
    ):
        try:
            c.execute(stmt)
        except sqlite3.OperationalError:
            pass

    c.execute(
        """
        CREATE TABLE IF NOT EXISTS food_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT,
            timestamp TEXT,
            food_name TEXT,
            sugar INTEGER,
            safety_status TEXT
        )
        """
    )
    try:
        c.execute("ALTER TABLE food_logs ADD COLUMN date_logged TEXT")
    except sqlite3.OperationalError:
        pass

    c.execute(
        """
        CREATE TABLE IF NOT EXISTS api_usage (
            username TEXT,
            date_str TEXT,
            count INTEGER DEFAULT 0,
            PRIMARY KEY (username, date_str)
        )
        """
    )

    conn.commit()
    conn.close()


init_db()


def get_ai_usage_today(username: str) -> int:
    today = datetime.now().strftime("%Y-%m-%d")
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT count FROM api_usage WHERE username=? AND date_str=?", (username, today))
    row = c.fetchone()
    conn.close()
    return int(row[0]) if row else 0


def consume_ai_quota(username: str):
    """Checks and increments daily AI quota. Returns (allowed, used_after, limit)."""
    today = datetime.now().strftime("%Y-%m-%d")
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT count FROM api_usage WHERE username=? AND date_str=?", (username, today))
    row = c.fetchone()
    current = int(row[0]) if row else 0
    if current >= DAILY_AI_LIMIT:
        conn.close()
        return False, current, DAILY_AI_LIMIT
    c.execute(
        """
        INSERT INTO api_usage (username, date_str, count) VALUES (?, ?, 1)
        ON CONFLICT(username, date_str) DO UPDATE SET count = count + 1
        """,
        (username, today),
    )
    conn.commit()
    conn.close()
    return True, current + 1, DAILY_AI_LIMIT


def get_user_dict(username: str):
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()
    c.execute("SELECT * FROM users WHERE username=?", (username,))
    row = c.fetchone()
    conn.close()
    if not row:
        return None
    d = dict(row)
    common_list = [x.strip() for x in (d.get("common_allergies") or "").split(",") if x.strip()]
    custom_raw = d.get("custom_allergies") or ""
    custom_list = [x.strip() for x in custom_raw.split(",") if x.strip()]
    return {
        "username": d["username"],
        "password": d["password"],
        "name": d.get("name") or "",
        "age": d.get("age") if d.get("age") is not None else 30,
        "weight": d.get("weight") if d.get("weight") is not None else 150,
        "sugar_goal": d.get("sugar_goal") if d.get("sugar_goal") else 50,
        "common_allergies": common_list,
        "custom_allergies": custom_raw,
        "custom_list": custom_list,
        "travel_mode": bool(d.get("travel_mode")),
        "travel_language": d.get("travel_language") or "Spanish",
        "fitness_profile": d.get("fitness_profile") or "Custom (Use Chat)",
    }


def save_user(
    username,
    password_hash,
    name,
    age,
    weight,
    sugar_goal,
    common_al,
    custom_al,
    travel_mode,
    travel_lang,
    fitness_profile="Custom (Use Chat)",
):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        """
        INSERT INTO users (
            username, password, name, age, weight, sugar_goal,
            common_allergies, custom_allergies, travel_mode, travel_language, fitness_profile
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(username) DO UPDATE SET
            password=excluded.password,
            name=excluded.name,
            age=excluded.age,
            weight=excluded.weight,
            sugar_goal=excluded.sugar_goal,
            common_allergies=excluded.common_allergies,
            custom_allergies=excluded.custom_allergies,
            travel_mode=excluded.travel_mode,
            travel_language=excluded.travel_language,
            fitness_profile=excluded.fitness_profile
        """,
        (
            username,
            password_hash,
            name,
            int(age),
            int(weight),
            max(1, int(sugar_goal)),
            common_al,
            custom_al,
            int(bool(travel_mode)),
            travel_lang,
            fitness_profile,
        ),
    )
    conn.commit()
    conn.close()


def update_password_hash(username: str, new_hash: str):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("UPDATE users SET password=? WHERE username=?", (new_hash, username))
    conn.commit()
    conn.close()


def update_fitness_profile_db(username: str, profile_text: str):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("UPDATE users SET fitness_profile=? WHERE username=?", (profile_text, username))
    conn.commit()
    conn.close()


def get_daily_logs(username: str, date_str: str):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        "SELECT id, timestamp, food_name, sugar, safety_status FROM food_logs "
        "WHERE username=? AND (date_logged=? OR date_logged IS NULL) ORDER BY id DESC",
        (username, date_str),
    )
    rows = c.fetchall()
    conn.close()
    return [
        {
            "id": r[0],
            "time": r[1],
            "food_name": r[2],
            "sugar": r[3] or 0,
            "safety_status": r[4] or "Safe",
        }
        for r in rows
    ]


def get_weekly_sugar(username: str):
    today = datetime.now().strftime("%Y-%m-%d")
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        "SELECT COALESCE(date_logged, ?) as dt, SUM(sugar) as total "
        "FROM food_logs WHERE username=? GROUP BY dt ORDER BY dt ASC LIMIT 14",
        (today, username),
    )
    rows = c.fetchall()
    conn.close()
    result = []
    for dt, total in rows:
        try:
            label = datetime.strptime(dt, "%Y-%m-%d").strftime("%b %d")
        except ValueError:
            label = dt
        result.append({"date": dt, "label": label, "total_sugar": int(total or 0)})
    return result


def get_all_logs(username: str):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        "SELECT timestamp, date_logged, food_name, sugar, safety_status "
        "FROM food_logs WHERE username=? ORDER BY date_logged ASC, id ASC",
        (username,),
    )
    rows = c.fetchall()
    conn.close()
    return rows


def add_log(username, timestamp, food_name, sugar, safety_status):
    date_logged = datetime.now().strftime("%Y-%m-%d")
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        "INSERT INTO food_logs (username, timestamp, food_name, sugar, safety_status, date_logged) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (username, timestamp, food_name, int(sugar), safety_status, date_logged),
    )
    conn.commit()
    conn.close()


def delete_log_item(username, log_id):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("DELETE FROM food_logs WHERE username=? AND id=?", (username, int(log_id)))
    conn.commit()
    conn.close()


def clear_daily_logs(username, date_str):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        "DELETE FROM food_logs WHERE username=? AND (date_logged=? OR date_logged IS NULL)",
        (username, date_str),
    )
    conn.commit()
    conn.close()


def build_state_payload(username: str):
    user = get_user_dict(username)
    if not user:
        return None
    today_str = datetime.now().strftime("%Y-%m-%d")
    daily_logs = get_daily_logs(username, today_str)
    total_sugar = sum(item["sugar"] for item in daily_logs)
    weekly = get_weekly_sugar(username)
    all_logs = get_all_logs(username)
    recent_logs = [
        {
            "date": r[1] or today_str,
            "time": r[0],
            "food_name": r[2],
            "sugar": r[3] or 0,
            "safety_status": r[4] or "Safe",
        }
        for r in reversed(all_logs[-30:])
    ]

    safe_user = {k: v for k, v in user.items() if k != "password"}
    return {
        "user": safe_user,
        "today": today_str,
        "daily_logs": daily_logs,
        "recent_logs": recent_logs,
        "total_sugar": total_sugar,
        "remaining_sugar": user["sugar_goal"] - total_sugar,
        "weekly_sugar": weekly,
        "total_log_count": len(all_logs),
        "ai_usage": {
            "used": get_ai_usage_today(username),
            "limit": DAILY_AI_LIMIT,
        },
    }


# --- Allergen Keyword Matcher (for zero-cost Open Food Facts Barcode lookups) ---
ALLERGEN_SYNONYMS = {
    "peanuts": ["peanut", "groundnut", "arachis", "en:peanuts"],
    "tree nuts": [
        "almond",
        "walnut",
        "cashew",
        "pecan",
        "pistachio",
        "hazelnut",
        "macadamia",
        "brazil nut",
        "pine nut",
        "tree nut",
        "en:nuts",
    ],
    "dairy": ["milk", "whey", "casein", "butter", "cheese", "cream", "yogurt", "lactose", "en:milk"],
    "gluten": ["wheat", "barley", "rye", "malt", "gluten", "spelt", "semolina", "en:gluten"],
    "soy": ["soy", "soya", "soybean", "tofu", "edamame", "lecithin", "en:soybeans"],
    "shellfish": ["shrimp", "prawn", "crab", "lobster", "clam", "mussel", "oyster", "scallop", "crustacean", "mollusc", "shellfish", "en:crustaceans", "en:molluscs"],
}


def detect_allergens_in_text(tracked_list, ingredients_text, allergen_tags):
    haystack = f"{ingredients_text or ''} {' '.join(allergen_tags or [])}".lower()
    found = []
    for allergen in tracked_list:
        key = allergen.strip().lower()
        terms = ALLERGEN_SYNONYMS.get(key, [key])
        if any(term in haystack for term in terms):
            found.append(allergen)
    return found


# --- Tornado Handlers ---
class BaseJSONHandler(tornado.web.RequestHandler):
    def set_default_headers(self):
        self.set_header("Cache-Control", "no-store")
        self.set_header("X-Content-Type-Options", "nosniff")
        self.set_header("X-Frame-Options", "SAMEORIGIN")

    def parse_json_body(self):
        try:
            return json.loads(self.request.body.decode("utf-8") or "{}")
        except json.JSONDecodeError:
            return {}

    def write_json(self, data, status=200):
        self.set_status(status)
        self.set_header("Content-Type", "application/json; charset=utf-8")
        self.write(json.dumps(data))

    def get_authed_username(self):
        raw = self.get_secure_cookie("fg_session")
        if not raw:
            return None
        return raw.decode("utf-8")

    def require_user(self):
        username = self.get_authed_username()
        if not username:
            self.write_json({"error": "Please sign in to continue."}, 401)
            return None
        user = get_user_dict(username)
        if not user:
            self.clear_cookie("fg_session")
            self.write_json({"error": "Session expired. Sign in again."}, 401)
            return None
        return user


class IndexHandler(tornado.web.RequestHandler):
    def get(self):
        self.set_header("Content-Type", "text/html; charset=utf-8")
        self.set_header("Cache-Control", "no-store")
        self.write((WEB_DIR / "index.html").read_text(encoding="utf-8"))


class ServiceWorkerHandler(tornado.web.RequestHandler):
    def get(self):
        self.set_header("Content-Type", "application/javascript; charset=utf-8")
        self.set_header("Service-Worker-Allowed", "/")
        self.set_header("Cache-Control", "no-store")
        self.write((WEB_DIR / "sw.js").read_text(encoding="utf-8"))


class ManifestHandler(tornado.web.RequestHandler):
    def get(self):
        self.set_header("Content-Type", "application/manifest+json; charset=utf-8")
        self.write((WEB_DIR / "manifest.json").read_text(encoding="utf-8"))


class HealthHandler(BaseJSONHandler):
    def get(self):
        self.write_json({"status": "ok", "service": "foodguard"})


class LoginHandler(BaseJSONHandler):
    def post(self):
        body = self.parse_json_body()
        username = (body.get("username") or "").strip()
        password = body.get("password") or ""

        if not username or not password:
            self.write_json({"error": "Enter both a username and password."}, 400)
            return
        if len(username) > 40 or not re.match(r"^[A-Za-z0-9._-]+$", username):
            self.write_json(
                {"error": "Username may contain letters, numbers, dots, underscores, or hyphens."},
                400,
            )
            return

        existing = get_user_dict(username)
        if existing:
            ok, needs_rehash = verify_password(password, existing["password"])
            if not ok:
                self.write_json({"error": "Incorrect password."}, 401)
                return
            if needs_rehash:
                update_password_hash(username, hash_password(password))
        else:
            if len(password) < 4:
                self.write_json({"error": "Password must be at least 4 characters."}, 400)
                return
            save_user(
                username,
                hash_password(password),
                username,
                30,
                150,
                50,
                "",
                "",
                0,
                "Spanish",
                "Custom (Use Chat)",
            )

        is_https = self.request.protocol == "https" or self.request.headers.get("X-Forwarded-Proto") == "https"
        self.set_secure_cookie(
            "fg_session",
            username,
            expires_days=30,
            httponly=True,
            samesite="Lax",
            secure=is_https,
        )
        self.write_json(build_state_payload(username))


class LogoutHandler(BaseJSONHandler):
    def post(self):
        self.clear_cookie("fg_session")
        self.write_json({"ok": True})


class StateHandler(BaseJSONHandler):
    def get(self):
        user = self.require_user()
        if not user:
            return
        self.write_json(build_state_payload(user["username"]))


class ProfileHandler(BaseJSONHandler):
    def post(self):
        user = self.require_user()
        if not user:
            return
        body = self.parse_json_body()
        username = user["username"]

        common_list = body.get("common_allergies", user["common_allergies"])
        if isinstance(common_list, list):
            common_str = ",".join([str(x).strip() for x in common_list if str(x).strip()])
        else:
            common_str = str(common_list or "")

        save_user(
            username=username,
            password_hash=user["password"],
            name=body.get("name", user["name"]),
            age=body.get("age", user["age"]),
            weight=body.get("weight", user["weight"]),
            sugar_goal=body.get("sugar_goal", user["sugar_goal"]),
            common_al=common_str,
            custom_al=body.get("custom_allergies", user["custom_allergies"]),
            travel_mode=body.get("travel_mode", user["travel_mode"]),
            travel_lang=body.get("travel_language", user["travel_language"]),
            fitness_profile=body.get("fitness_profile", user["fitness_profile"]),
        )
        self.write_json(build_state_payload(username))


class BarcodeLookupHandler(BaseJSONHandler):
    """Zero-AI-cost grocery barcode check using Open Food Facts API."""

    def post(self):
        user = self.require_user()
        if not user:
            return

        body = self.parse_json_body()
        raw_code = re.sub(r"\D+", "", str(body.get("barcode") or ""))
        if len(raw_code) < 6 or len(raw_code) > 18:
            self.write_json({"error": "Enter a valid numeric barcode (6–18 digits)."}, 400)
            return

        try:
            resp = requests.get(
                f"https://world.openfoodfacts.org/api/v2/product/{raw_code}.json",
                headers={"User-Agent": "FoodGuard/1.0 (https://foodguard.app)"},
                timeout=8,
            )
            data = resp.json()
        except Exception as exc:
            self.write_json({"error": f"Could not reach Open Food Facts: {exc}"}, 502)
            return

        if data.get("status") != 1 or not data.get("product"):
            self.write_json(
                {
                    "error": f"Barcode {raw_code} wasn't found in Open Food Facts. Try typing the product name or taking a photo instead."
                },
                404,
            )
            return

        p = data["product"]
        brand = (p.get("brands") or "").split(",")[0].strip()
        name = (p.get("product_name") or p.get("product_name_en") or "Packaged Product").strip()
        full_name = f"{brand} {name}".strip() if brand and brand.lower() not in name.lower() else name

        ingredients = p.get("ingredients_text_en") or p.get("ingredients_text") or ""
        allergen_tags = p.get("allergens_tags") or []
        traces_tags = p.get("traces_tags") or []
        nutriments = p.get("nutriments") or {}

        sugar_serving = nutriments.get("sugars_serving")
        sugar_100g = nutriments.get("sugars_100g")
        serving_size = p.get("serving_size") or ""

        if sugar_serving is not None:
            sugar_grams = int(round(float(sugar_serving)))
            sugar_basis = f"per serving ({serving_size})" if serving_size else "per serving"
        elif sugar_100g is not None:
            sugar_grams = int(round(float(sugar_100g)))
            sugar_basis = "per 100g (serving size not listed)"
        else:
            sugar_grams = 0
            sugar_basis = "not reported on label"

        tracked = user["common_allergies"] + user["custom_list"]
        matched_direct = detect_allergens_in_text(tracked, ingredients, allergen_tags)
        matched_traces = [
            a
            for a in detect_allergens_in_text(tracked, "", traces_tags)
            if a not in matched_direct
        ]

        today_str = datetime.now().strftime("%Y-%m-%d")
        daily_logs = get_daily_logs(user["username"], today_str)
        total_sugar = sum(item["sugar"] for item in daily_logs)
        remaining_sugar = user["sugar_goal"] - total_sugar

        if not tracked:
            alert_status = "info"
        elif matched_direct or matched_traces:
            alert_status = "danger"
        else:
            alert_status = "safe"

        # Build concise clinical markdown breakdown
        lines = ["### Official Label Allergen Check"]
        if matched_direct:
            lines.append(
                f"- **Contains tracked allergens:** **{', '.join(matched_direct)}** found on the official product label."
            )
        if matched_traces:
            lines.append(
                f"- **Cross-contact warning:** Label lists traces of **{', '.join(matched_traces)}**."
            )
        if not matched_direct and not matched_traces:
            if tracked:
                lines.append(
                    f"- None of your tracked allergens ({', '.join(tracked)}) appeared in the Open Food Facts label data. Always inspect the physical package."
                )
            else:
                lines.append("- No tracked allergens configured in your profile.")

        if ingredients:
            preview_ing = ingredients[:320] + ("..." if len(ingredients) > 320 else "")
            lines.append(f"- **Listed ingredients:** {preview_ing}")

        lines.append("\n### Verified Label Sugar")
        lines.append(f"- **{sugar_grams}g sugar** {sugar_basis} (Barcode `{raw_code}`).")

        lines.append("\n### Safe Performance Portion")
        if alert_status == "danger":
            lines.append(
                f"- **Do not consume.** Contains or may contain **{', '.join(matched_direct + matched_traces)}**."
            )
        elif sugar_grams > 0 and sugar_grams > remaining_sugar:
            if remaining_sugar <= 0:
                lines.append(
                    f"- You have already reached your {user['sugar_goal']}g daily sugar cap. Skip this item or save it for tomorrow."
                )
            else:
                frac = max(0.25, round(remaining_sugar / sugar_grams, 2))
                lines.append(
                    f"- You have **{remaining_sugar}g** left today. Cap your portion at roughly **{int(frac * 100)}% of a serving** (~{remaining_sugar}g sugar) to stay on track for **{user['fitness_profile']}**."
                )
        else:
            left_after = remaining_sugar - sugar_grams
            lines.append(
                f"- One standard serving fits cleanly inside your daily limit, leaving **{left_after}g** remaining today."
            )

        if alert_status == "danger" or sugar_grams > remaining_sugar:
            lines.append("\n### Safe Swaps")
            lines.append(
                "- Try plain rice cakes with sunflower seed butter, fresh berries with pumpkin seeds, or roasted chickpeas (always check labels)."
            )

        safety_label = "Allergen Found" if alert_status == "danger" else "Safe"
        add_log(
            username=user["username"],
            timestamp=datetime.now().strftime("%I:%M %p"),
            food_name=full_name,
            sugar=sugar_grams,
            safety_status=safety_label,
        )

        state = build_state_payload(user["username"])
        state["analysis"] = {
            "food_name": full_name,
            "sugar": sugar_grams,
            "alert_status": alert_status,
            "safety_status": safety_label,
            "source": "barcode",
            "markdown": "\n".join(lines),
        }
        self.write_json(state)


class AnalyzeFoodHandler(BaseJSONHandler):
    def post(self):
        user = self.require_user()
        if not user:
            return
        if not API_KEY:
            self.write_json({"error": "GOOGLE_API_KEY is missing in .env."}, 500)
            return

        body = self.parse_json_body()
        mode = (body.get("mode") or "single").strip().lower()  # "single" or "menu"
        text_food = (body.get("text") or "").strip()
        image_data = body.get("image_base64") or ""

        if not text_food and not image_data:
            self.write_json({"error": "Provide a food name or photo."}, 400)
            return

        allowed, used, limit = consume_ai_quota(user["username"])
        if not allowed:
            self.write_json(
                {
                    "error": f"Daily AI limit reached ({used}/{limit}). Barcode scans remain unlimited and free."
                },
                429,
            )
            return

        today_str = datetime.now().strftime("%Y-%m-%d")
        daily_logs = get_daily_logs(user["username"], today_str)
        total_sugar = sum(item["sugar"] for item in daily_logs)
        remaining_sugar = user["sugar_goal"] - total_sugar

        tracked = user["common_allergies"] + user["custom_list"]
        allergies_str = ", ".join(tracked) if tracked else "None selected"
        has_tracked = len(tracked) > 0
        travel_prompt = (
            f"Travel Mode is ON: include key allergen warnings in both English and {user['travel_language']}."
            if user["travel_mode"]
            else ""
        )

        if mode == "menu":
            prompt = f"""
            You are a clinical allergy and sports nutrition assistant reviewing a restaurant menu.

            User profile:
            - Tracked Allergens: {allergies_str}
            - Remaining Sugar Today: {remaining_sugar}g (Daily limit {user['sugar_goal']}g)
            - Active Athletic Goal: {user['fitness_profile']}

            Read the menu text or photo provided and categorize the dishes cleanly:
            ### Safest Picks
            List 2–4 dishes least likely to contain ({allergies_str}) and best aligned with {user['fitness_profile']}.

            ### Ask Server First
            List dishes with possible hidden sauces, oils, or cross-contact risk for ({allergies_str}). State what to ask.

            ### Avoid
            List dishes that clearly contain ({allergies_str}) or exceed the remaining {remaining_sugar}g sugar budget.

            {travel_prompt}
            Keep it concise, scannable, and use plain Markdown bullet points.
            """
        else:
            source_desc = (
                f"The user asked for nutrition and allergen details on: {text_food}."
                if text_food
                else "Analyze the food shown in the attached photo."
            )
            prompt = f"""
            You are a concise, clinical nutrition, allergy, and sports performance assistant.

            User profile:
            - Age: {user['age']}
            - Weight: {user['weight']} lbs
            - Daily Sugar Goal: {user['sugar_goal']}g
            - Remaining Sugar Today: {remaining_sugar}g
            - Active Athletic Goal: {user['fitness_profile']}

            {source_desc}

            Respond clearly using these exact Markdown sections (keep each tight and factual):
            ### Allergen Check
            Check for the user's tracked allergens ({allergies_str}). If any are present or likely via cross-contact, call them out clearly in **bold**. Also list other major allergens if present.

            ### Nutrition & Sugar Estimate
            Estimate grams of sugar (and key protein/carb notes) in a standard serving.

            ### Safe Performance Portion
            Read the user's remaining sugar budget ({remaining_sugar}g). If high in sugar, calculate a strict exact portion limit so they stay under their daily sugar limit and support their {user['fitness_profile']} goal (e.g., exact piece count and remaining grams left). If low in sugar, advise a practical athletic portion.

            ### Meal Plan Note
            2 concise sentences grading whether this supports or hinders {user['fitness_profile']}.

            ### Safe Swaps
            If any tracked allergen is present OR the item uses more than half of the remaining {remaining_sugar}g sugar budget, suggest 2 concrete allergy-safe alternatives that fit {user['fitness_profile']}. Otherwise give 1 simple pairing tip (like adding protein or hydration).

            {travel_prompt}

            At the absolute end of your response, output these exact machine flags on their own lines (no backticks or code blocks):
            If ANY tracked allergen ({allergies_str}) is present: YES_USER_ALLERGY
            If NONE are present: NO_USER_ALLERGY
            SUGAR_EXTRACTED: [integer grams]
            FOOD_NAME: [short primary food name]
            """

        try:
            model = genai.GenerativeModel("gemini-2.5-flash")
            if image_data:
                if "," in image_data:
                    image_data = image_data.split(",", 1)[1]
                img_bytes = base64.b64decode(image_data)
                img = Image.open(io.BytesIO(img_bytes))
                response = model.generate_content([prompt, img])
            else:
                response = model.generate_content(prompt)

            raw = response.text or ""

            if mode == "menu":
                state = build_state_payload(user["username"])
                state["analysis"] = {
                    "food_name": "Restaurant Menu Breakdown",
                    "sugar": None,
                    "alert_status": "info",
                    "safety_status": "Menu Scan",
                    "source": "menu",
                    "markdown": raw.strip(),
                }
                self.write_json(state)
                return

            alert_status = "info"
            if "YES_USER_ALLERGY" in raw and has_tracked:
                alert_status = "danger"
            elif "NO_USER_ALLERGY" in raw and has_tracked:
                alert_status = "safe"

            cleaned = raw.replace("YES_USER_ALLERGY", "").replace("NO_USER_ALLERGY", "").strip()

            extracted_grams = 0
            m_sugar = re.search(r"SUGAR_EXTRACTED:\s*(\d+)", cleaned)
            if m_sugar:
                extracted_grams = int(m_sugar.group(1))
                cleaned = re.sub(r"SUGAR_EXTRACTED:\s*\d+", "", cleaned).strip()

            food_name = text_food or "Scanned meal"
            m_name = re.search(r"FOOD_NAME:\s*(.+)", cleaned)
            if m_name:
                food_name = m_name.group(1).strip()
                cleaned = re.sub(r"FOOD_NAME:.*", "", cleaned).strip()

            safety_label = "Allergen Found" if alert_status == "danger" else "Safe"
            add_log(
                username=user["username"],
                timestamp=datetime.now().strftime("%I:%M %p"),
                food_name=food_name,
                sugar=extracted_grams,
                safety_status=safety_label,
            )

            state = build_state_payload(user["username"])
            state["analysis"] = {
                "food_name": food_name,
                "sugar": extracted_grams,
                "alert_status": alert_status,
                "safety_status": safety_label,
                "source": "ai",
                "markdown": cleaned,
            }
            self.write_json(state)
        except Exception as exc:
            self.write_json({"error": f"Analysis failed: {exc}"}, 500)


class ClearLogsHandler(BaseJSONHandler):
    def post(self):
        user = self.require_user()
        if not user:
            return
        body = self.parse_json_body()
        log_id = body.get("log_id")
        if log_id is not None:
            delete_log_item(user["username"], log_id)
        else:
            clear_daily_logs(user["username"], datetime.now().strftime("%Y-%m-%d"))
        self.write_json(build_state_payload(user["username"]))


class ExportCSVHandler(BaseJSONHandler):
    def get(self):
        user = self.require_user()
        if not user:
            return
        logs = get_all_logs(user["username"])
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["Date", "Time", "Food Name", "Sugar (g)", "Safety Status"])
        for time_logged, date_logged, food_name, sugar, safety_status in logs:
            writer.writerow([date_logged or "", time_logged, food_name, sugar, safety_status])
        self.set_header("Content-Type", "text/csv; charset=utf-8")
        self.set_header("Content-Disposition", 'attachment; filename="my_health_report.csv"')
        self.write(buf.getvalue())


class CoachArchetypeHandler(BaseJSONHandler):
    def post(self):
        user = self.require_user()
        if not user:
            return
        body = self.parse_json_body()
        archetype = (body.get("archetype") or "Custom (Use Chat)").strip()

        update_fitness_profile_db(user["username"], archetype)
        plan_md = ""
        if archetype != "Custom (Use Chat)" and API_KEY:
            allowed, used, limit = consume_ai_quota(user["username"])
            if not allowed:
                self.write_json({"error": f"Daily AI limit reached ({used}/{limit})."}, 429)
                return
            try:
                model = genai.GenerativeModel("gemini-2.5-flash")
                prompt = f"""
                You are an expert sports performance and nutrition coach.
                Build a focused training and nutrition overview for:
                - Name: {user['name'] or user['username']}
                - Age: {user['age']}
                - Weight: {user['weight']} lbs
                - Archetype: {archetype}

                Include:
                ### Weekly Training Split
                Concise schedule with focus areas, sets/reps, and recovery notes.

                ### Macro & Hydration Strategy
                Daily protein/carb/fat balance, hydration targets, and pre/post-session timing.

                Use clean Markdown headings, tables, and bullet points. No HTML.
                """
                plan_md = model.generate_content(prompt).text or ""
            except Exception as exc:
                plan_md = f"Could not generate plan: {exc}"

        state = build_state_payload(user["username"])
        state["plan_markdown"] = plan_md
        self.write_json(state)


class CoachChatHandler(BaseJSONHandler):
    def post(self):
        user = self.require_user()
        if not user:
            return
        if not API_KEY:
            self.write_json({"error": "GOOGLE_API_KEY is missing in .env."}, 500)
            return

        allowed, used, limit = consume_ai_quota(user["username"])
        if not allowed:
            self.write_json({"error": f"Daily AI limit reached ({used}/{limit})."}, 429)
            return

        body = self.parse_json_body()
        history = body.get("history") or []
        history_text = "\n".join(
            f"{m.get('role', 'user').capitalize()}: {m.get('content', '')}" for m in history[-12:]
        )
        tracked = user["common_allergies"] + user["custom_list"]
        allergies_str = ", ".join(tracked) if tracked else "None"

        prompt = f"""
        You are a knowledgeable, practical sports performance and nutrition coach.

        Athlete profile:
        - Name: {user['name'] or user['username']}
        - Age: {user['age']}
        - Weight: {user['weight']} lbs
        - Daily Sugar Goal: {user['sugar_goal']}g
        - Tracked Allergies: {allergies_str}
        - Active Fitness Profile: {user['fitness_profile']}

        Conversation:
        {history_text}

        Reply clearly and practically. Never recommend foods containing the user's tracked allergies.
        If the user's message changes or refines their sport goal, split, or injury modification, append this exact line at the very end (not in a code block):
        UPDATED_FITNESS_PROFILE: [concise updated athletic goal summary]
        """

        try:
            model = genai.GenerativeModel("gemini-2.5-flash")
            reply = model.generate_content(prompt).text or ""
            updated_goal = None
            m = re.search(r"UPDATED_FITNESS_PROFILE:\s*(.+)", reply)
            if m:
                updated_goal = m.group(1).strip()
                reply = re.sub(r"UPDATED_FITNESS_PROFILE:.*", "", reply).strip()
                update_fitness_profile_db(user["username"], updated_goal)

            state = build_state_payload(user["username"])
            state["reply"] = reply
            state["updated_goal"] = updated_goal
            self.write_json(state)
        except Exception as exc:
            self.write_json({"error": f"Coach error: {exc}"}, 500)


class TranslateChefCardHandler(BaseJSONHandler):
    def post(self):
        user = self.require_user()
        if not user:
            return
        if not API_KEY:
            self.write_json({"error": "GOOGLE_API_KEY is missing in .env."}, 500)
            return

        allowed, used, limit = consume_ai_quota(user["username"])
        if not allowed:
            self.write_json({"error": f"Daily AI limit reached ({used}/{limit})."}, 429)
            return

        body = self.parse_json_body()
        language = (body.get("language") or "Spanish").strip()
        tracked = user["common_allergies"] + user["custom_list"]
        allergies_str = ", ".join(tracked) if tracked else "None"

        prompt = f"""
        Translate this emergency restaurant allergy card accurately and naturally into {language}.
        Return ONLY valid JSON with these exact keys (no markdown fences):
        {{
          "heading": "ALLERGY ALERT — ATTENTION CHEF",
          "allergens": ["translated allergen 1", "translated allergen 2"],
          "protocol": "I have a life-threatening food allergy to the ingredients listed above. Please use clean utensils, separate prep surfaces, and fresh gloves to prevent cross-contamination."
        }}
        Allergens to translate: {allergies_str}
        """

        try:
            model = genai.GenerativeModel("gemini-2.5-flash")
            raw = (model.generate_content(prompt).text or "").strip()
            raw = re.sub(r"^```json\s*|\s*```$", "", raw, flags=re.IGNORECASE).strip()
            data = json.loads(raw)
            self.write_json({"language": language, "translation": data})
        except Exception as exc:
            self.write_json({"error": f"Translation failed: {exc}"}, 500)


def make_app():
    routes = [
        (r"/", IndexHandler),
        (r"/sw.js", ServiceWorkerHandler),
        (r"/manifest.json", ManifestHandler),
        (r"/health", HealthHandler),
        (r"/api/login", LoginHandler),
        (r"/api/logout", LogoutHandler),
        (r"/api/state", StateHandler),
        (r"/api/profile", ProfileHandler),
        (r"/api/analyze", AnalyzeFoodHandler),
        (r"/api/barcode", BarcodeLookupHandler),
        (r"/api/logs/clear", ClearLogsHandler),
        (r"/api/export", ExportCSVHandler),
        (r"/api/coach/archetype", CoachArchetypeHandler),
        (r"/api/coach/chat", CoachChatHandler),
        (r"/api/chef-card/translate", TranslateChefCardHandler),
        (r"/static/(.*)", tornado.web.StaticFileHandler, {"path": str(WEB_DIR)}),
    ]
    if LANDING_DIR.exists():
        routes.append(
            (
                r"/welcome/?(.*)",
                tornado.web.StaticFileHandler,
                {"path": str(LANDING_DIR), "default_filename": "index.html"},
            )
        )
    return tornado.web.Application(routes, cookie_secret=get_cookie_secret())


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8502"))
    app = make_app()
    app.listen(port)
    print(f"FoodGuard running at http://localhost:{port}", flush=True)
    tornado.ioloop.IOLoop.current().start()
