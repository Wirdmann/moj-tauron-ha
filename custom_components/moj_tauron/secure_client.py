"""Experimental read-only TAURON transport. No Home Assistant installation yet."""
import logging
from urllib.parse import urlsplit, urljoin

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
                try:
                    host = urlsplit(request.url).hostname
                    origin = "portal" if host == PORTAL else "login" if host == LOGIN else "other"
                except (ValueError, TypeError):
                    origin = "invalid"
                _LOGGER.warning("TAURON_DIAG policy_block origin=%s method=%s redirect_hop=%d",
                                origin, request.method if request.method in ("GET", "POST") else "other", hop)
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
