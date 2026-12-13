"""Cargador y validador de contratos de transporte (ADR-0007)."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

VALID_PROVENANCE = ("observado", "congelado", "probing", "pendiente", "descartado")
VALID_AUTH = (
    "none",
    # ADR-0011: credenciales del operador, no de un tercero.
    "api_key",
    "session_cookie",
    "firebase_idtoken",
    "firebase_idtoken_user",
    "supabase_jwt",
    "garena_code",
)
#: Valores que se guardan en el vault del operador.
OPERATOR_AUTH = ("api_key", "session_cookie")
VALID_TITULARIDAD = ("propietario", "operador", "tercero")
Q = chr(39) + chr(34)


@dataclass(frozen=True)
class SurfaceContract:
    name: str
    provenance: str = "pendiente"
    billing_enabled: bool = False
    evidence: tuple[str, ...] = field(default_factory=tuple)
    limite_dia: int | None = None
    region_soportada: tuple[str, ...] = field(default_factory=tuple)
    host: str = ""
    url: str = ""
    method: str = ""
    auth: str = "none"
    titularidad: str = "tercero"
    sha256: tuple[str, ...] = field(default_factory=tuple)

    def can_charge(self) -> bool:
        return bool(
            self.provenance == "observado"
            and self.billing_enabled
            and self.evidence
            and self.limite_dia
            and self.host
            and self.url
        )


def _split_list(val: str) -> list[str]:
    s = val.strip()
    if s.startswith("[") and s.endswith("]"):
        inner = s[1:-1].strip()
        return [x.strip().strip(Q) for x in inner.split(",") if x.strip()] if inner else []
    c = s.strip(Q)
    return [c] if c else []


def _parse_surfaces_yaml(raw_text: str) -> dict[str, Any]:
    data: dict[str, Any] = {
        "version": 1,
        "procedencia_por_defecto": "pendiente",
        "env_prefix": "MIRROR_",
        "superficies": [],
    }
    cur: dict[str, Any] | None = None
    lst: str | None = None
    for raw_line in raw_text.splitlines():
        line = raw_line.split("#", 1)[0].rstrip()
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip(" "))
        st = line.strip()
        if indent == 0 and ":" in st and not st.endswith(":"):
            k, v = [p.strip().strip(Q) for p in st.split(":", 1)]
            cur, lst = None, None
            data[k] = int(v) if v.isdigit() else v
        elif indent == 0 and st == "superficies:":
            cur, lst = None, None
        elif st.startswith("- nombre:") or st.startswith("- name:"):
            _, _, value = st[2:].partition(":")
            cur = {
                "name": value.strip().strip(Q),
                "host": "",
                "url": "",
                "method": "",
                "auth": "none",
                "titularidad": "tercero",
                "procedencia": data.get("procedencia_por_defecto", "pendiente"),
                "habilitado_cobro": False,
                "evidencia": [],
                "sha256": [],
                "limite_dia": None,
                "region_soportada": [],
            }
            data["superficies"].append(cur)
            lst = None
        elif cur is not None:
            if st in ("evidencia: []", "evidence: []"):
                cur["evidencia"], lst = [], None
            elif st == "sha256: []":
                cur["sha256"], lst = [], None
            elif st in ("region_soportada: []", "regions: []"):
                cur["region_soportada"], lst = [], None
            elif st in ("evidencia:", "evidence:"):
                cur["evidencia"], lst = [], "evidencia"
            elif st == "sha256:":
                cur["sha256"], lst = [], "sha256"
            elif st in ("region_soportada:", "regions:"):
                cur["region_soportada"], lst = [], "region_soportada"
            elif lst is not None and st.startswith("- "):
                iv = st[2:].strip().strip(Q)
                if iv:
                    cur[lst].append(iv)
            elif ":" in st:
                lst = None
                k, v = [p.strip() for p in st.split(":", 1)]
                if k in ("region_soportada", "regions") and v.startswith("["):
                    cur["region_soportada"] = _split_list(v)
                elif k == "sha256" and v.startswith("["):
                    cur["sha256"] = _split_list(v)
                else:
                    vc = v.strip(Q)
                    cur[k] = vc.lower() == "true" if vc.lower() in ("true", "false") else (
                        int(vc) if vc.isdigit() else vc
                    )
    return data


def load_surface_contracts(contract_path: Path) -> list[SurfaceContract]:
    if not contract_path.exists():
        raise FileNotFoundError(f"Contrato no encontrado: {contract_path}")
    raw = contract_path.read_text(encoding="utf-8")
    loaded: dict[str, Any]
    try:
        import yaml  # type: ignore[import-not-found]

        y = yaml.safe_load(raw)
        loaded = y if isinstance(y, dict) else _parse_surfaces_yaml(raw)
    except Exception:
        loaded = _parse_surfaces_yaml(raw)
    def_prov = str(loaded.get("procedencia_por_defecto", "pendiente")).strip()
    if def_prov not in VALID_PROVENANCE:
        def_prov = "pendiente"
    out: list[SurfaceContract] = []
    for item in loaded.get("superficies") or []:
        if not isinstance(item, dict):
            continue
        name = str(item.get("nombre") or item.get("name") or "").strip()
        if not name:
            continue
        prov = str(item.get("provenance") or item.get("procedencia") or def_prov).strip()
        if prov not in VALID_PROVENANCE:
            prov = "pendiente"
        enabled = bool(item.get("habilitado_cobro", item.get("billing_enabled", False)))
        ev_raw = item.get("evidencia") if item.get("evidencia") is not None else (item.get("evidence") or [])
        ev = tuple(str(x).strip() for x in ev_raw if str(x).strip())
        raw_lim = item.get("limite_dia")
        lim: int | None = None
        if raw_lim not in (None, ""):
            try:
                pi = int(raw_lim)
                lim = pi if pi > 0 else None
            except (TypeError, ValueError):
                lim = None
        rr = item.get("region_soportada") if item.get("region_soportada") is not None else (item.get("regions") or [])
        regs = _split_list(rr) if isinstance(rr, str) else [str(r).strip().upper() for r in rr if str(r).strip()]
        if prov == "observado" and not ev:
            enabled = False
        sha_raw = item.get("sha256") or []
        if isinstance(sha_raw, str):
            sha_raw = [sha_raw]
        sha = tuple(str(x).strip() for x in sha_raw if str(x).strip())
        auth = str(item.get("auth") or "none").strip().lower()
        if auth not in VALID_AUTH:
            auth = "none"
        titularidad = str(item.get("titularidad") or "tercero").strip().lower()
        if titularidad not in VALID_TITULARIDAD:
            titularidad = "tercero"
        method = str(item.get("method") or item.get("metodo") or "").strip().upper()
        out.append(
            SurfaceContract(
                name=name,
                provenance=prov,
                billing_enabled=enabled,
                evidence=ev,
                limite_dia=lim,
                region_soportada=tuple(dict.fromkeys(regs)),
                host=str(item.get("host") or "").strip(),
                url=str(item.get("url") or "").strip(),
                method=method,
                auth=auth,
                titularidad=titularidad,
                sha256=sha,
            )
        )
    return out
