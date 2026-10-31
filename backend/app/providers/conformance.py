"""Executable conformance spec for an authorized LIKES 999 egress service.

The native provider talks to the outside world through exactly one seam,
:class:`~app.providers.native.DispatchTransport`. ``HttpJsonTransport`` is the
concrete implementation of that seam over HTTP+JSON. This module turns the
seam's *contract* into a runnable checklist, so a would-be service can be
verified instead of trusted.

Two things live here:

* :data:`CONTRACT` -- the written contract, as data. It is the answer to "what
  must an authorized service provide?" in a form both a human and the checker
  read.
* :func:`run_conformance` -- the checker. Given a configured transport (or a
  base URL and key) it exercises the contract and returns a
  :class:`ConformanceReport`. It never asserts a delivery the service did not
  prove: an increase in the *independently read* counter is the only evidence
  that counts.

Running it against a real service performs real dispatches. It is therefore
opt-in: the CLI refuses unless ``--i-have-authorization`` is passed, and it is
never invoked by the test suite against a remote host.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .native import (
    DispatchTransport,
    HttpJsonTransport,
    TransportAccepted,
    TransportError,
)

# --------------------------------------------------------------------------- #
# The contract, as data
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class ContractField:
    name: str
    required: bool
    description: str


@dataclass(frozen=True)
class ProviderContract:
    """The written contract an authorized egress service must satisfy.

    Every field is part of the *documentation* deliverable; the checker only
    automates the subset that can be observed over the wire.
    """

    version: str
    fields: tuple[ContractField, ...]

    def to_dict(self) -> dict:
        return {
            "version": self.version,
            "fields": [
                {"name": f.name, "required": f.required, "description": f.description}
                for f in self.fields
            ],
        }


CONTRACT = ProviderContract(
    version="1.0",
    fields=(
        ContractField(
            "base_url",
            True,
            "HTTPS origin of the service. No default: an unset base URL keeps "
            "the transport inert.",
        ),
        ContractField(
            "api_key",
            True,
            "Per-operator credential, obtained legitimately. Sent as the "
            "`x-api-key` header. Never stored in the app or the repo.",
        ),
        ContractField(
            "read_path",
            True,
            "GET path returning the counter for a UID. Query: `uid`, `region`. "
            "Body: `{\"likes\": <int>}`. Must read through a source independent "
            "of the dispatch path, or confirmation is impossible.",
        ),
        ContractField(
            "dispatch_path",
            True,
            "POST path applying likes. Headers: `x-api-key`, optional "
            "`x-operation-id`. Body: `{\"uid\",\"region\",\"amount\"}`. "
            "Body on success: `{\"success\": true, \"request_id\": <str>, "
            "\"likes_enviados\": <int>}`.",
        ),
        ContractField(
            "regions",
            True,
            "The region codes the service actually supports, declared "
            "explicitly. Silence is not coverage.",
        ),
        ContractField(
            "authorization_reference",
            True,
            "A written clause, ticket or URL proving the operator may integrate "
            "this service. Absent it, `dispatch_allowed` is fail-closed.",
        ),
        ContractField(
            "operation_id_honoured",
            False,
            "When true, the service deduplicates on `x-operation-id`, so a "
            "repeated operation cannot double-apply. Recommended.",
        ),
    ),
)


# --------------------------------------------------------------------------- #
# Report
# --------------------------------------------------------------------------- #
@dataclass
class CheckResult:
    name: str
    passed: bool
    detail: str = ""

    def to_dict(self) -> dict:
        return {"name": self.name, "passed": self.passed, "detail": self.detail}


@dataclass
class ConformanceReport:
    results: list[CheckResult] = field(default_factory=list)

    def add(self, name: str, passed: bool, fail_detail: str = "", *, info: str = "") -> None:
        """Record a check.

        ``fail_detail`` explains a failure and is shown only when the check
        fails; ``info`` is always shown (e.g. the before/after counters).
        """
        detail = info if passed else fail_detail
        self.results.append(CheckResult(name, passed, detail))

    @property
    def passed(self) -> bool:
        return bool(self.results) and all(r.passed for r in self.results)

    @property
    def failures(self) -> list[CheckResult]:
        return [r for r in self.results if not r.passed]

    def summary(self) -> str:
        total = len(self.results)
        ok = total - len(self.failures)
        head = f"{ok}/{total} comprobaciones superadas"
        if self.failures:
            lines = [head] + [f"  FALLA: {r.name} - {r.detail}" for r in self.failures]
            return "\n".join(lines)
        return head

    def to_dict(self) -> dict:
        return {"passed": self.passed, "results": [r.to_dict() for r in self.results]}


# --------------------------------------------------------------------------- #
# The checker
# --------------------------------------------------------------------------- #
def run_conformance(
    transport: DispatchTransport,
    *,
    uid: str,
    region: str,
    amount: int,
) -> ConformanceReport:
    """Exercise ``transport`` against the contract and report each check.

    Read-only until the dispatch checks; the caller owns authorization. Nothing
    here retries an uncertain operation, and a service claim is never treated
    as proof: confirmation requires the independently read counter to rise.
    """
    report = ConformanceReport()

    # 1. The transport must be fully configured.
    report.add(
        "transport_configured",
        bool(transport.configured),
        "el transporte no esta configurado (faltan URL, clave o rutas)",
    )
    if not transport.configured:
        return report

    # 2. Region must be declared.
    report.add(
        "region_declared",
        region in tuple(getattr(transport, "regions", ())),
        f"la region '{region}' no esta declarada por el servicio",
    )

    # 3. Independent read must work before we touch anything.
    before: int | None = None
    try:
        before = transport.read_counter(uid, region)
    except TransportError as exc:
        report.add("read_counter", False, f"{exc.code}: {exc.message}")
    except Exception as exc:  # noqa: BLE001
        report.add("read_counter", False, f"excepcion inesperada: {type(exc).__name__}")
    else:
        report.add(
            "read_counter",
            isinstance(before, int),
            f"se esperaba un entero, se obtuvo {type(before).__name__}",
            info=f"contador inicial = {before}",
        )
    if not isinstance(before, int):
        return report

    report.add(
        "independent_reads_declared",
        bool(getattr(transport, "independent_reads", False)),
        "el transporte no declara lecturas independientes; la confirmacion seria imposible",
    )

    # 4. A real dispatch must be accepted and carry a request id.
    accepted: TransportAccepted | None = None
    try:
        accepted = transport.dispatch(uid, region, amount, operation_id="conformance-1")
    except TransportError as exc:
        report.add("dispatch_accepted", False, f"{exc.code}: {exc.message}")
    except Exception as exc:  # noqa: BLE001
        report.add("dispatch_accepted", False, f"excepcion inesperada: {type(exc).__name__}")
    else:
        ok = isinstance(accepted, TransportAccepted) and bool(accepted.request_id)
        report.add(
            "dispatch_accepted",
            ok,
            "la respuesta no trae un request_id utilizable",
            info=f"request_id = {accepted.request_id}",
        )

    # 5. The only proof that counts: the counter rose on an independent read.
    after: int | None = None
    try:
        after = transport.read_counter(uid, region)
    except Exception:  # noqa: BLE001
        after = None
    report.add(
        "counter_increased",
        isinstance(after, int) and after > before,
        f"antes={before} despues={after}; sin subida no hay entrega confirmada",
        info=f"antes={before} despues={after}",
    )

    # 6. Duplicate protection, when the service claims it.
    if getattr(transport, "honours_operation_id", False):
        try:
            transport.dispatch(uid, region, amount, operation_id="conformance-1")
            recheck = transport.read_counter(uid, region)
        except Exception:  # noqa: BLE001
            recheck = None
        report.add(
            "duplicate_not_reapplied",
            isinstance(recheck, int) and isinstance(after, int) and recheck == after,
            f"un segundo envio con el mismo id volvio a aplicar (antes={after}, despues={recheck})",
            info=f"contador tras el reintento = {recheck}",
        )

    return report


def build_http_transport(
    *,
    base_url: str,
    api_key: str,
    read_path: str,
    dispatch_path: str,
    regions: tuple[str, ...],
    timeout: float = 15.0,
) -> HttpJsonTransport:
    """Build the HTTP transport from the contract's required fields."""
    return HttpJsonTransport(
        base_url=base_url,
        api_key=api_key,
        read_path=read_path,
        dispatch_path=dispatch_path,
        regions=regions,
        timeout=timeout,
    )


# --------------------------------------------------------------------------- #
# CLI -- opt-in, never run against a remote host by the test suite
# --------------------------------------------------------------------------- #
def _main(argv: list[str] | None = None) -> int:  # pragma: no cover - thin CLI
    import argparse
    import json

    parser = argparse.ArgumentParser(
        description=(
            "Verifica que un servicio de salida cumple el contrato de GRIID.online. "
            "Ejecuta envios REALES; por eso exige --i-have-authorization."
        )
    )
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--api-key", required=True)
    parser.add_argument("--read-path", default="/v1/counter")
    parser.add_argument("--dispatch-path", default="/v1/like")
    parser.add_argument("--regions", default="BR")
    parser.add_argument("--uid", required=True)
    parser.add_argument("--amount", type=int, default=1)
    parser.add_argument("--i-have-authorization", action="store_true")
    args = parser.parse_args(argv)

    if not args.i_have_authorization:
        print(
            "Rechazado: este verificador realiza envios reales. Confirma que "
            "tienes autorizacion escrita del propietario del UID y del servicio "
            "con --i-have-authorization."
        )
        return 2

    transport = build_http_transport(
        base_url=args.base_url,
        api_key=args.api_key,
        read_path=args.read_path,
        dispatch_path=args.dispatch_path,
        regions=tuple(r.strip() for r in args.regions.split(",") if r.strip()),
    )
    report = run_conformance(
        transport, uid=args.uid, region=args.regions.split(",")[0].strip(), amount=args.amount
    )
    print(json.dumps(report.to_dict(), indent=2, ensure_ascii=False))
    return 0 if report.passed else 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(_main())
