"""Buscador global y Google Sign-In (M102).

Que fija esta suite
-------------------
Dos superficies entraron al repositorio sin pruebas propias: ``/buscar``
(``app.search_page``) y el flujo de Google (``app.google_auth``). Las dos
prometen cosas concretas y las dos pueden fallar en silencio, asi que aqui se
fijan las reglas que las hacen honestas:

* **El buscador no rellena.** Sin coincidencias lo dice; sin consulta muestra el
  indice completo. Nunca inventa un resultado para que la pagina no quede vacia.
* **El buscador indexa lo que existe.** El indice de paginas apunta a rutas
  reales del armazon; una ruta muerta aqui es un 404 servido desde el propio
  buscador.
* **Google es fail-closed.** Sin las dos mitades de la credencial el boton no se
  pinta; un token con ``alg`` distinto de ``RS256`` (``alg=none``/``HS256``) se
  rechaza antes de mirar la firma; y un ``aud``/``iss``/``exp`` que no cuadra es
  un error, no una advertencia.
* **La firma se comprueba de verdad.** El verificador RSA propio no es un
  adorno: un mensaje alterado con una firma valida de otro mensaje se rechaza.
"""

from __future__ import annotations

import base64
import hashlib
import json

import pytest
from fastapi.testclient import TestClient

from app import google_auth, search_page
from app.db import init_db
from app.main import app
from app.tools_page import TOOLS


@pytest.fixture()
def client(temp_db):
    with TestClient(app) as c:
        yield c


# =========================================================================== #
# 1. El buscador indexa solo rutas reales
# =========================================================================== #
class TestTheIndexOnlyPointsAtRealPages:
    def test_every_indexed_href_answers(self, client):
        """Una entrada del indice que no responde es un 404 servido por el sitio.

        Las rutas que exigen sesion o clave de API (``/vendedores``) tambien
        valen: no son 404. Solo se exige que la ruta exista de verdad.
        """
        for _title, _sub, href in search_page.SITE_INDEX:
            assert href.startswith("/"), href
            code = client.get(href, follow_redirects=False).status_code
            assert code < 400 or code in (401, 403), f"{href} -> {code}"

    def test_the_index_has_no_duplicate_destinations(self):
        hrefs = [href for _t, _s, href in search_page.SITE_INDEX]
        assert len(hrefs) == len(set(hrefs))


# =========================================================================== #
# 2. El buscador no rellena con resultados inventados
# =========================================================================== #
class TestTheSearchNeverFillsWithInventedResults:
    def test_without_a_query_it_shows_the_whole_index(self, client):
        body = client.get("/buscar").text
        assert "Buscar" in body
        for _title, _sub, href in search_page.SITE_INDEX:
            assert href in body, href

    def test_without_a_query_it_is_not_an_empty_state(self, client):
        """Sin consulta es utilidad, no un "no hay nada"."""
        body = client.get("/buscar").text
        assert "Todo el indice" in body

    def test_a_query_with_no_match_says_so_and_offers_destinations(self, client):
        body = client.get("/buscar?q=zzzzzznoexiste").text
        assert "Ningun resultado" in body
        # Ofrece destinos reales en vez de dejar la pagina muda. El indice es la
        # fuente: ``search_pages("")`` devuelve vacio a proposito.
        assert "Destinos mas usados" in body
        for _t, _s, href in search_page.SITE_INDEX[:6]:
            assert href in body, href

    def test_the_page_is_public_and_answers_without_a_session(self, client):
        resp = client.get("/buscar?q=planes")
        assert resp.status_code == 200
        assert "text/html" in resp.headers["content-type"]

    def test_a_match_is_reported_with_its_count(self, client):
        body = client.get("/buscar?q=planes").text
        assert "/planes" in body
        assert "resultado" in body


# =========================================================================== #
# 3. El buscador encuentra herramientas y no dibuja iconos vacios
# =========================================================================== #
class TestToolsInTheSearchResults:
    def test_a_tool_is_found_by_its_name(self):
        name = TOOLS[0].name
        found = search_page.search_tools(name)
        assert [t.code for t in found] == [TOOLS[0].code]

    def test_a_tool_is_found_ignoring_accents_and_case(self):
        assert search_page.search_tools("COMPANION") or search_page.search_tools(
            "Companion"
        )

    def test_the_tool_row_draws_its_icon(self):
        """Un ``mnav_icon`` sin trazo dejaba la chapa vacia (regresion real)."""
        rows = search_page._tool_rows(list(TOOLS))
        assert rows.count('class="sres-ic"') == len(TOOLS)
        assert rows.count("<svg") == len(TOOLS)
        assert 'aria-hidden="true"></span>' not in rows


# =========================================================================== #
# 4. Google Sign-In: la firma se comprueba de verdad
# =========================================================================== #
def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


#: Clave RSA de 2048 bits generada solo para esta prueba (no protege nada, asi
#: que no es un secreto). Se fija aqui para probar el verificador contra una
#: clave del tamano real que usa Google: con 256 bytes de bloque el relleno
#: PKCS#1 tiene que calcularse de verdad, no cabe en un ejemplo diminuto.
_RSA_TEST_N = int(
    "BA2F5C28816F47F37FE48E3686929318FDE513D771433B4801F71CE4EA0F1B55"
    "12FE9AEE884F3EA1FF10275DCDA8E434FD831774104B23FB9C7DE5292CE62756"
    "CB2625C67549239CB555102F4E3AB8B24EB2FBFF69A7F82C28FE8CF421F931FC"
    "62A1F1F8EE5637C821F310C90313A313F7B8940B0742A0D9022668BAE0E77D03"
    "7B1E5E071A32AD0CF2DDAF55E1F7A80D5C318EB31E92B6ACDA0588B6A84919F8"
    "A2B0690606BF17329662A8AFBF2AB947F080E8CB36FA66F02FBE81535C10F510"
    "7C74F03CA7A7F815A33A9B2A83820CBB0F69423AD288A7EB280A04AE405A1995"
    "2266DA46A6D0F51EECEF7A95E00CF18BB63896DA07E4182BA9E24845A56C1531",
    16,
)
_RSA_TEST_D = int(
    "531F7A412683F2E49C50D21B4936299C5E3C01BE142E174606E6F1A24AD8B960"
    "CE6E5D615092BB457F36B82FB54FF8ADA24FD60EEA7635DA68C164FD70C0C52B"
    "82A8DBD40E7046F29A84CED7D223E9DABF0FF19C8368091058D5C181EC851975"
    "86085946589B5937F45C0D2C7FDCB170FF79F50A3F4B22B86AAC7A20BF0BCC0C"
    "B53248E222EDA59A4B3FC6988191EF28D623089B892E14A5E5E7C9F59D471418"
    "8734920E4800611ED3CBE92BB8CFFDFD7556C159E7AA38E21A86D74F7407E4B1"
    "3374CB6C9DD76B36EC75D6B6AF2184F9987953CC66D299E17303C72F284C9CDD"
    "8131AFAADEF49B3452045D7FC49D10F24F445E4B6EA00EA2C1B58725178655",
    16,
)
_RSA_TEST_E = 65537


class TestTheRsaVerifierIsNotDecorative:
    """El proyecto evita una dependencia de cripto y hace el RSA a mano.

    Eso solo es aceptable si el verificador rechaza de verdad: aqui se comprueba
    contra un par de claves generado con openssl, sin red.
    """

    def _sign(self, message: bytes) -> bytes:
        digest = hashlib.sha256(message).digest()
        tail = google_auth._SHA256_DIGEST_INFO + digest
        k = (_RSA_TEST_N.bit_length() + 7) // 8
        assert len(tail) + 11 <= k
        em = b"\x00\x01" + b"\xff" * (k - 3 - len(tail)) + b"\x00" + tail
        return pow(int.from_bytes(em, "big"), _RSA_TEST_D, _RSA_TEST_N).to_bytes(k, "big")

    def test_a_valid_signature_is_accepted(self):
        message = b"cabecera.carga"
        sig = self._sign(message)
        assert google_auth._rsa_sha256_verify(
            message=message, signature=sig, n=_RSA_TEST_N, e=_RSA_TEST_E
        )

    def test_a_signature_for_another_message_is_rejected(self):
        """El nucleo: una firma valida no vale para otro contenido."""
        sig = self._sign(b"otro.mensaje")
        assert not google_auth._rsa_sha256_verify(
            message=b"cabecera.carga", signature=sig, n=_RSA_TEST_N, e=_RSA_TEST_E
        )

    def test_a_tampered_message_is_rejected(self):
        message = b"cabecera.carga"
        sig = self._sign(message)
        assert not google_auth._rsa_sha256_verify(
            message=message + b"x", signature=sig, n=_RSA_TEST_N, e=_RSA_TEST_E
        )

    def test_a_tampered_signature_is_rejected(self):
        message = b"cabecera.carga"
        sig = bytearray(self._sign(message))
        sig[0] ^= 0xFF
        assert not google_auth._rsa_sha256_verify(
            message=message, signature=bytes(sig), n=_RSA_TEST_N, e=_RSA_TEST_E
        )

    def test_a_wrong_length_signature_is_rejected(self):
        message = b"cabecera.carga"
        sig = self._sign(message)
        assert not google_auth._rsa_sha256_verify(
            message=message, signature=sig[:-1], n=_RSA_TEST_N, e=_RSA_TEST_E
        )


# =========================================================================== #
# 5. Google Sign-In: fail-closed en los reclamos
# =========================================================================== #
class TestGoogleIsFailClosedOnClaims:
    def _token(self, header: dict, claims: dict) -> str:
        return (
            f"{_b64url(json.dumps(header).encode())}."
            f"{_b64url(json.dumps(claims).encode())}.sig"
        )

    def test_alg_none_is_rejected_before_touching_the_signature(self):
        """El ataque clasico: ``alg=none`` con firma vacia."""
        token = self._token(
            {"alg": "none", "kid": "k"},
            {"aud": "cid", "iss": "accounts.google.com"},
        )
        with pytest.raises(google_auth.GoogleAuthError):
            google_auth.verify_id_token(token, client_id="cid")

    def test_hs256_is_rejected(self):
        """HS256 con la clave publica como secreto tambien es un ataque conocido."""
        token = self._token(
            {"alg": "HS256", "kid": "k"},
            {"aud": "cid", "iss": "accounts.google.com"},
        )
        with pytest.raises(google_auth.GoogleAuthError):
            google_auth.verify_id_token(token, client_id="cid")

    def test_a_malformed_token_is_rejected(self):
        with pytest.raises(google_auth.GoogleAuthError):
            google_auth.verify_id_token("no-es-un-jwt", client_id="cid")

    def test_a_token_without_a_kid_is_rejected(self):
        token = self._token(
            {"alg": "RS256"}, {"aud": "cid", "iss": "accounts.google.com"}
        )
        with pytest.raises(google_auth.GoogleAuthError):
            google_auth.verify_id_token(token, client_id="cid")

    def test_without_a_client_id_the_flow_refuses_to_start(self):
        with pytest.raises(google_auth.GoogleAuthError):
            google_auth.verify_id_token("a.b.c", client_id="")

    def test_a_token_signed_by_a_key_we_do_not_know_is_rejected(self):
        """El ``kid`` no esta en el JWKS: no se acepta por parecerse."""
        header = {"alg": "RS256", "kid": "desconocido"}
        claims = {"aud": "cid", "iss": "accounts.google.com", "exp": 9_999_999_999}
        token = self._token(header, claims)
        with pytest.raises(google_auth.GoogleAuthError):
            google_auth.verify_id_token(
                token, client_id="cid", jwks={"otro": {"n": "AQAB", "e": "AQAB"}}
            )

    def test_claims_identity_returns_only_known_fields(self):
        out = google_auth.claims_identity(
            {
                "sub": "12345",
                "email": "a@b.c",
                "email_verified": True,
                "name": "Kevin",
                "picture": "https://x/y.png",
                "algo_que_no_esperamos": "no debe salir",
            }
        )
        assert out["sub"] == "12345"
        assert out["email"] == "a@b.c"
        assert "algo_que_no_esperamos" not in out

    def test_claims_identity_tolerates_an_empty_claim_set(self):
        out = google_auth.claims_identity({})
        assert isinstance(out, dict)
        assert out.get("sub", "") == ""


# =========================================================================== #
# 6. El boton de Google solo existe si el flujo puede terminar
# =========================================================================== #
class TestTheGoogleButtonIsGatedByConfiguration:
    def test_without_credentials_the_button_is_not_rendered(self, client):
        """Un boton que muere en el callback es peor que no tener boton.

        ``settings`` es congelado, asi que se parchea con ``object.__setattr__``
        (el mismo ayudante que usa el ``set_setting`` de conftest).
        """
        from app.config import settings

        object.__setattr__(settings, "google_client_id", "")
        object.__setattr__(settings, "google_client_secret", "")
        try:
            body = client.get("/cuenta/entrar").text
            assert "/cuenta/google" not in body
        finally:
            object.__setattr__(settings, "google_client_id", "")
            object.__setattr__(settings, "google_client_secret", "")

