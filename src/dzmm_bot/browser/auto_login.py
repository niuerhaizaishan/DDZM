import json
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import time
from urllib.parse import urlsplit

from playwright.sync_api import Error as PlaywrightError, TimeoutError as PlaywrightTimeout

from .session import BrowserSession


_AIKDA_LOGIN_URLS = {"https://www.aikda.com/sign-in", "https://aikda.com/sign-in"}
_RELOGIN_COOLDOWN_SECONDS = 1800
_SAME_ORIGIN_FORM = (
    "button => new URL(button.getAttribute('formaction') || button.form.action, "
    "location.href).origin === location.origin"
)
_VERIFICATION = (
    'iframe[src*="challenges.cloudflare.com"], iframe[src*="recaptcha"], '
    'iframe[src*="hcaptcha"], input[autocomplete="one-time-code"]'
)


class AutomaticPlatformLogin:
    def __init__(self, session: BrowserSession) -> None:
        self._session = session
        self._attempt_path = session.profile_path / ".dzmm-auto-login-attempt.json"

    def attempt(self, *, clear_session: bool = False) -> str:
        login_url = self._session.login_url
        if login_url is None or login_url not in _AIKDA_LOGIN_URLS:
            return "unsupported_login_url"
        if not self._can_attempt():
            return "manual_login_or_cooldown_required"
        self._record_attempt("started")
        try:
            outcome = self._sign_in(login_url, clear_session=clear_session)
        except PlaywrightError:
            outcome = "browser_error"
        self._record_attempt(outcome)
        return outcome

    def acknowledge_manual_recovery(self) -> None:
        self._attempt_path.unlink(missing_ok=True)

    def _can_attempt(self) -> bool:
        try:
            attempt = json.loads(self._attempt_path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return True
        except (OSError, ValueError):
            return False
        if not isinstance(attempt, dict) or attempt.get("outcome") != "authenticated":
            return False
        recorded_at = attempt.get("recorded_at")
        return isinstance(recorded_at, (int, float)) and time() - recorded_at >= _RELOGIN_COOLDOWN_SECONDS

    def _record_attempt(self, outcome: str) -> None:
        self._attempt_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=self._attempt_path.parent, delete=False
        ) as handle:
            temp_path = Path(handle.name)
            try:
                json.dump({"outcome": outcome, "recorded_at": time()}, handle)
            except BaseException:
                handle.close()
                temp_path.unlink(missing_ok=True)
                raise
        try:
            temp_path.replace(self._attempt_path)
        finally:
            temp_path.unlink(missing_ok=True)

    def _sign_in(self, login_url: str, *, clear_session: bool) -> str:
        page = self._session.open_login_page(clear_session=clear_session)
        if page.url != login_url:
            return "authenticated" if self._session.probe_platform_identity().usable else "unexpected_login_page"
        if self._verification_visible(page):
            return "verification_required"

        email_selector = 'input#email[type="email"]'
        password_selector = 'input#password[type="password"]'
        form = page.locator("form").filter(has=page.locator(email_selector)).filter(has=page.locator(password_selector))
        if form.count() != 1 or form.locator('button[type="submit"]').count() != 1:
            return "login_form_changed"
        submit = form.locator('button[type="submit"]')
        if not submit.evaluate(_SAME_ORIGIN_FORM):
            return "unexpected_form_destination"

        try:
            page.wait_for_function(
                """([url, email, password]) => location.href === url
                    && Boolean(document.querySelector(email)?.value.trim())
                    && Boolean(document.querySelector(password)?.value)""",
                arg=[login_url, email_selector, password_selector],
                timeout=6500,
            )
        except PlaywrightTimeout:
            return "verification_required" if self._verification_visible(page) else "autofill_not_available"
        if page.url != login_url or self._verification_visible(page):
            return "verification_or_navigation_required"
        if not submit.evaluate(_SAME_ORIGIN_FORM):
            return "unexpected_form_destination"
        submit.click(timeout=5000)
        try:
            page.wait_for_url(lambda url: url != login_url, timeout=8000)
        except PlaywrightTimeout:
            pass
        if self._verification_visible(page):
            return "verification_required"
        current = urlsplit(page.url)
        target = urlsplit(login_url)
        if (current.scheme, current.netloc) != (target.scheme, target.netloc):
            return "external_verification_required"
        if not self._session.probe_platform_identity().usable:
            return "login_not_confirmed"
        return "authenticated"

    @staticmethod
    def _verification_visible(page) -> bool:
        return any(element.is_visible() for element in page.locator(_VERIFICATION).all())
