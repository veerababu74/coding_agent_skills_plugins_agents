from pathlib import Path
from textwrap import dedent

import pytest
from security_check import check_paths, check_source, main

VULNERABLE = {
    "PCS101": """
        app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True)
    """,
    "PCS102": """
        claims = jwt.decode(token, options={"verify_signature": False})
    """,
    "PCS104": """
        @csrf_exempt
        def webhook(request): ...
    """,
    "PCS105": """
        html = mark_safe(f"<b>{user.name}</b>")
    """,
    "PCS106": """
        cursor.execute(f"SELECT * FROM users WHERE name = '{name}'")
    """,
    "PCS107": """
        stored = hashlib.sha256(password.encode()).hexdigest()
    """,
    "PCS108": """
        if request_token == settings.api_token:
            allow()
    """,
    "PCS109": """
        class UserSerializer(ModelSerializer):
            class Meta:
                model = User
                fields = "__all__"
    """,
    "PCS110": """
        logger.info("login attempt for %s with %s", username, password)
    """,
    "PCS111": """
        reset_token = "".join(random.choices(ALPHABET, k=32))
    """,
    "PCS112": """
        try:
            run()
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc))
    """,
}

SAFE = {
    "PCS101": """
        app.add_middleware(CORSMiddleware, allow_origins=settings.origins, allow_credentials=True)
        app.add_middleware(CORSMiddleware, allow_origins=["*"])
    """,
    "PCS102": """
        claims = jwt.decode(token, key, algorithms=["RS256"], audience="api")
    """,
    "PCS104": """
        @login_required
        def webhook(request): ...
    """,
    "PCS105": """
        html = mark_safe("<br>")
        html = format_html("<b>{}</b>", user.name)
    """,
    "PCS106": """
        cursor.execute("SELECT * FROM users WHERE name = %s", (name,))
        session.execute(text("SELECT 1 FROM t WHERE id = :id"), {"id": ident})
    """,
    "PCS107": """
        digest = hashlib.sha256(payload).hexdigest()
        stored = PasswordHasher().hash(password)
    """,
    "PCS108": """
        if hmac.compare_digest(request_token, settings.api_token):
            allow()
        if token is None or token == "":
            deny()
        if token_type == "bearer":
            pass
    """,
    "PCS109": """
        class UserSerializer(ModelSerializer):
            class Meta:
                model = User
                fields = ("id", "email")
    """,
    "PCS110": """
        logger.info("login attempt for %s", username)
    """,
    "PCS111": """
        reset_token = secrets.token_urlsafe(32)
        delay = random.uniform(0.1, 0.5)
    """,
    "PCS112": """
        try:
            run()
        except Exception as exc:
            logger.exception("run failed")
            raise HTTPException(status_code=500, detail="Internal error") from exc
    """,
}


def codes(source: str, name: str = "app.py") -> list[str]:
    return [f.code for f in check_source(dedent(source), Path(name))]


@pytest.mark.parametrize("code", sorted(VULNERABLE))
def test_vulnerable_code_is_flagged(code: str) -> None:
    assert codes(VULNERABLE[code]) == [code]


@pytest.mark.parametrize("code", sorted(SAFE))
def test_safe_code_passes(code: str) -> None:
    assert codes(SAFE[code]) == []


def test_jwt_without_pinned_algorithms_is_flagged() -> None:
    assert codes("jwt.decode(token, key)") == ["PCS102"]


def test_flask_cors_and_django_cors_settings() -> None:
    assert codes("CORS(app, origins='*', supports_credentials=True)") == ["PCS101"]
    assert codes("CORS_ALLOW_ALL_ORIGINS = True") == ["PCS101"]


def test_django_settings_only_in_production_settings_modules() -> None:
    source = "DEBUG = True\nALLOWED_HOSTS = ['*']\n"
    assert codes(source, "config/settings/production.py") == ["PCS103", "PCS103"]
    assert codes(source, "config/settings/dev.py") == []
    assert codes(source, "app/views.py") == []


def test_sql_concatenation_and_format_are_flagged() -> None:
    assert codes('db.execute("DELETE FROM t WHERE id=" + ident)') == ["PCS106"]
    assert codes('Model.objects.raw("SELECT * FROM t WHERE x={}".format(x))') == ["PCS106"]


def test_secret_returned_from_token_function_using_random() -> None:
    source = """
        def make_otp():
            return str(random.randint(100000, 999999))
    """
    assert codes(source) == ["PCS111"]


def test_traceback_in_response_is_flagged() -> None:
    source = """
        try:
            run()
        except ValueError:
            return JSONResponse({"error": traceback.format_exc()}, status_code=500)
    """
    assert codes(source) == ["PCS112"]


def test_inline_ignore_requires_matching_code() -> None:
    flagged = 'cursor.execute(f"SELECT {col} FROM t")'
    assert codes(flagged + "  # security: ignore[PCS106] col is from an allow-list") == []
    assert codes(flagged + "  # security: ignore[PCS101]") == ["PCS106"]
    assert codes(flagged + "  # design: ignore") == ["PCS106"]


def test_project_config_disables_rules(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text('[tool.pycraft.security]\ndisable = ["PCS104"]\n')
    (tmp_path / "views.py").write_text("@csrf_exempt\ndef hook(request): ...\n")
    assert check_paths([tmp_path]) == []


def test_cli_exit_codes(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    bad = tmp_path / "bad.py"
    bad.write_text(dedent(VULNERABLE["PCS106"]))
    assert main([str(bad), "--format", "github"]) == 1
    assert "title=PCS106" in capsys.readouterr().out
    bad.write_text(dedent(SAFE["PCS106"]))
    assert main([str(bad)]) == 0
