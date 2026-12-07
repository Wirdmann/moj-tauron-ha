"""Experimental read-only TAURON transport. No Home Assistant installation yet."""
import logging
from datetime import date, datetime
from zoneinfo import ZoneInfo
from urllib.parse import urlsplit, urljoin, urlunsplit

import requests

from .vendor_tauron import TauronClient, AuthenticationError
from .vendor_tauron import parsers

_LOGGER = logging.getLogger(__name__)

PORTAL = "moj.tauron.pl"
LOGIN = "logowanie.tauron.pl"
AUTH_PATH = "/realms/ext/login-actions/authenticate"
LOGIN_PATH = "/realms/ext/protocol/cas/login"
GET_PATHS = frozenset({
    "/", "/Home/Pages/Pulpit", "/Home/Pages/Faktury",
    "/Home/Pages/archiwum-dokumentow", "/Home/Pages/lista-wplat",
    "/Home/Pages/historia-odczytow-licznika-prad",
    "/Home/Pages/historia-odczytow-licznika-prad/szczegoly",
    "/api/sitecore/EbokInvoices/GetInvoices",
    "/api/sitecore/EbokInvoices/GetInstallmentSchedule",
    "/api/sitecore/EbokArchiveDocuments/GetDocuments",
    "/api/sitecore/EbokPaymentsHistory/GetPayments",
    "/api/sitecore/EnergyConsumption/Monthly",
    "/api/sitecore/EnergyConsumption/ByPoint",
    "/api/sitecore/EnergyConsumption/ByPointAndZone",
})
POST_PATHS = frozenset({
    "/api/sitecore/EbokInvoiceList/LoadMoreInvoicesProducts",
    "/api/sitecore/EbokShortListPP/LoadMoreProduct",
    "/api/sitecore/MeterReadingContractorsElectricity/LoadMoreProduct",
})


class SecurityError(requests.RequestException):
    """Safe message; never include URL, request, response or credentials."""


def checked_url(method: str, url: str) -> tuple[str, str]:
    try:
        u = urlsplit(url)
        if (u.scheme != "https" or u.username is not None or u.password is not None
                or u.port not in (None, 443) or u.fragment):
            raise ValueError
        host, path = u.hostname, u.path or "/"
    except (ValueError, TypeError):
        raise SecurityError("Niedozwolony adres HTTPS") from None
    if host == PORTAL and ((method == "GET" and path in GET_PATHS)
                           or (method == "POST" and path in POST_PATHS)):
        return host, path
    if host == LOGIN and ((method == "GET" and path in ("/login", LOGIN_PATH))
                          or (method == "POST" and path == AUTH_PATH)):
        return host, path
    raise SecurityError("Niedozwolona domena, metoda lub ścieżka TAURON")


ENERGY_LIST = "/Home/Pages/historia-odczytow-licznika-prad"
ENERGY_DETAIL = ENERGY_LIST + "/szczegoly"
ENERGY_GET_PATHS = frozenset({ENERGY_LIST, ENERGY_DETAIL,
    "/api/sitecore/EnergyConsumption/Monthly",
    "/api/sitecore/EnergyConsumption/ByPoint",
    "/api/sitecore/EnergyConsumption/ByPointAndZone"})


def energy_get_url(path: str) -> str:
    """Resolve only known read-only energy routes to their canonical HTTPS URL.
    Browser-relative links and fragments must not broaden the network allowlist.
    Unknown paths, foreign origins, userinfo and nonstandard ports stay blocked.
    """
    base = "https://" + PORTAL
    for parent in (base + "/", base + ENERGY_LIST, base + ENERGY_DETAIL):
        try:
            u = urlsplit(urljoin(parent, path))
            if (u.scheme != "https" or u.hostname != PORTAL
                    or u.username is not None or u.password is not None
                    or u.port not in (None, 443)):
                continue
            canonical = next((p for p in ENERGY_GET_PATHS
                              if u.path.rstrip("/").lower() == p.lower()), None)
            if canonical:
                return urlunsplit(("https", PORTAL, canonical, u.query, ""))
        except (ValueError, TypeError):
            continue
    raise SecurityError("Nieznany adres odczytu energii")


def blocked_url_details(url: str) -> tuple[str, str, bool]:
    """Only log static route classifications, never arbitrary paths or parameters."""
    try:
        u = urlsplit(url)
        origin = "portal" if u.hostname == PORTAL else "login" if u.hostname == LOGIN else "other"
        known = next((p for p in GET_PATHS | POST_PATHS | {LOGIN_PATH, AUTH_PATH, "/login"}
                      if u.path.rstrip("/").lower() == p.rstrip("/").lower()), None)
        route = known if known else "unknown"
        return origin, route, bool(u.fragment)
    except (ValueError, TypeError):
        return "invalid", "unknown", False


class ReadOnlySession(requests.Session):
    """Checks the prepared request before every actual network dispatch."""
    def __init__(self):
        super().__init__()
        self.trust_env = False
        self.verify = True
        self.max_redirects = 8

    def send(self, request, **kwargs):
        follow = kwargs.pop("allow_redirects", True)
        # Never allow external proxy settings or disable TLS verification.
        if kwargs.get("verify", True) is not True or kwargs.get("proxies"):
            raise SecurityError("Niedozwolone ustawienia TLS lub proxy")
        kwargs.update(verify=True, proxies={}, allow_redirects=False)
        history = []
        for hop in range(self.max_redirects + 1):
            try:
                checked_url(request.method, request.url)
            except SecurityError:
                origin, route, fragment = blocked_url_details(request.url)
                _LOGGER.warning("TAURON_DIAG policy_block origin=%s method=%s redirect_hop=%d route=%s fragment=%s",
                                origin, request.method if request.method in ("GET", "POST") else "other", hop, route, fragment)
                raise
            if hop and request.method != "GET":
                raise SecurityError("Przekierowanie ponawiające zapis zostało zablokowane")
            try:
                response = super().send(request, **kwargs)
            except requests.RequestException as err:
                _LOGGER.warning("TAURON_DIAG transport_error type=%s hop=%d", type(err).__name__, hop)
                raise
            if response.status_code >= 400:
                _LOGGER.warning("TAURON_DIAG http_status=%d hop=%d", response.status_code, hop)
            if not follow or not response.is_redirect:
                response.history = history
                return response
            next_request = response.next
            if next_request is None or hop == self.max_redirects:
                response.close()
                raise SecurityError("Nieprawidłowe przekierowanie lub przekroczony limit")
            history.append(response)
            response.close()
            request = next_request
        raise SecurityError("Przekroczony limit przekierowań")


class SecureTauronClient(TauronClient):
    """Vendor SDK with a restrictive transport; no file-based sessions."""
    def __init__(self, username: str, password: str):
        super().__init__(username, password, session=ReadOnlySession(), timeout=20)

    def _energy_context(self, payer):
        # Do not let a relative detail link be resolved against the site root
        # when it actually refers to the current page.
        from .vendor_tauron.client import PAGE_ENERGY
        from .vendor_tauron import ParseError
        p = self.get_payer(payer)
        stage = "list"
        try:
            links = {}
            for html in self._list_rows(PAGE_ENERGY):
                links.update(parsers.parse_energy_detail_links(html))
            stage = "detail_link"
            url = links.get(p.number)
            if url is None:
                raise ParseError("energy detail link missing")
            url = energy_get_url(url)
            if urlsplit(url).path != ENERGY_DETAIL:
                raise SecurityError("Nieprawidłowa ścieżka szczegółów energii")
            stage = "detail_page"
            ctx = parsers.parse_energy_context(self._get_html(url))
            stage = "monthly_link"
            monthly = energy_get_url(ctx.monthly_url)
            if urlsplit(monthly).path != "/api/sitecore/EnergyConsumption/Monthly":
                raise SecurityError("Nieprawidłowa ścieżka miesięcznego zużycia")
            # Use canonical, confirmed endpoint; the API receives its own
            # billing number/date parameters from the parsed context.
            from dataclasses import replace
            return replace(ctx, monthly_url=monthly)
        except Exception as err:
            _LOGGER.warning("TAURON_DIAG energy_stage=%s type=%s", stage, type(err).__name__)
            raise

    def get_monthly_consumption(self, payer=None, *, years=None, date_from=None, date_to=None):
        """Read the confirmed year-to-year endpoint for an authenticated electricity payer."""
        from .vendor_tauron import ParseError
        from .vendor_tauron.client import _months_ago
        stage = "monthly_payer"
        try:
            self._ensure_login()
            p = self.get_payer(payer)
            if p.medium.strip().casefold() != "prąd" or not p.number.isascii() or not p.number.isdecimal():
                raise ParseError("invalid electricity payer")
            today = datetime.now(ZoneInfo("Europe/Warsaw")).date()
            earliest = _months_ago(72, today)
            if not years or date_from is not None or date_to is not None:
                raise ParseError("year-to-year mode required")
            if any(type(y) is not int or not earliest.year <= y <= today.year for y in years):
                raise ParseError("energy years outside supported range")
            stage = "monthly_direct"
            out = []
            for year in sorted(set(years)):
                start, end = max(date(year, 1, 1), earliest), min(date(year, 12, 31), today)
                params = {"billingNumber": p.number, "yearToYear": "true",
                          "from": start.isoformat(), "to": end.isoformat()}
                rows = parsers.parse_monthly(self._get_json(
                    "/api/sitecore/EnergyConsumption/Monthly",
                    "EnergyConsumption/Monthly", params=params))
                if any(r.year != year or not start.month <= r.month <= end.month for r in rows):
                    raise ParseError("monthly response outside requested range")
                out.extend(rows)
            _LOGGER.debug("TAURON_DIAG energy_stage=monthly_direct result=ok months=%d", len(out))
            return out
        except Exception as err:
            _LOGGER.warning("TAURON_DIAG energy_stage=%s type=%s", stage, type(err).__name__)
            raise

    def save_session(self):
        # Deliberately disable even if session_file was set later.
        return None

    def close(self):
        self.session.cookies.clear()
        self._logged_in = False
        self._payers = None
        self.session.close()

    def login(self):
        self._logged_in = False
        self._payers = None
        self.session.cookies.clear()
        if not self.username or not self.password:
            raise AuthenticationError("Brak danych logowania")
        self.diagnostic_stage = "initial_get"
        r = self.session.get(self.base_url + "/", timeout=self.timeout)
        r.raise_for_status()
        host, path = checked_url("GET", r.url)
        form = parsers.soup_of(r.text).select_one("form#kc-form-login")
        # Require a recognized login form. Unexpected login flows fail closed.
        if host != LOGIN or path != LOGIN_PATH or form is None or not form.get("action"):
            raise AuthenticationError("Nie rozpoznano formularza logowania TAURON")
        self.diagnostic_stage = "validate_form_action"
        action = urljoin(r.url, str(form["action"]))
        if checked_url("POST", action) != (LOGIN, AUTH_PATH):
            raise SecurityError("Niedozwolony adres formularza logowania")
        self.diagnostic_stage = "credential_post"
        r = self.session.post(action, data={"username": self.username,
            "password": self.password, "credentialId": ""}, timeout=self.timeout)
        r.raise_for_status()
        if urlsplit(r.url).hostname != PORTAL:
            self.session.cookies.clear()
            raise AuthenticationError("Logowanie nie powiodło się lub wymaga dodatkowego kroku")
        self._logged_in = True
        self.diagnostic_stage = "authenticated"

    def probe(self):
        """Confirm that authenticated payer data is available, not only a redirect."""
        self.diagnostic_stage = "payer_fetch"
        try:
            self._ensure_login()
            self.diagnostic_stage = "payer_fetch"
            payers = self.get_payers(refresh=True)
        except Exception as err:
            _LOGGER.warning("TAURON_DIAG stage=%s type=%s", self.diagnostic_stage, type(err).__name__)
            raise
        if not payers:
            _LOGGER.warning("TAURON_DIAG stage=payer_fetch result=no_payers")
            raise AuthenticationError("Nie znaleziono danych płatnika po logowaniu")
        return payers
