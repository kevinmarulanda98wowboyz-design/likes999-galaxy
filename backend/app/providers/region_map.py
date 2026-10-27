"""Region codes and their server clusters, as documented by third parties.

This module encodes *what public third-party documentation claims*, and marks
each claim with its evidence level. It is deliberately separated from
``config.py`` (which holds our own allowlist) so that "we accept this code" and
"someone claims this code maps to that cluster" never get confused.

Source of the mapping below
---------------------------
``CebolinhaWiz/free-fire-api`` README (GitHub, read 2026-10-27) states that
queries are grouped by cluster host:

* ``clientbp.ggblueshark.com`` — SG, ID, ME, VN, TH, CIS, EU, TW, MY, PK, BD
* ``client.ind.freefiremobile.com`` — IND
* ``client.us.freefiremobile.com`` — BR, US, NA, LATAM

That repository is **unlicensed, unaudited and unofficial**, and its README
explicitly says its sample responses "do not represent the real structure
received from Garena's official server". We therefore treat the mapping as a
*low-confidence hypothesis*, useful only to reason about ambiguity. It is not
used to send anything and it is not a source of truth.

The source lists **only** ``BR, US, NA, LATAM`` under the US cluster. ``SAC``
appears in our own allowlist (``LIKES999_ALLOWED_REGIONS``) but **no source we
read documents its cluster**; we group it with the US cluster as an explicit,
labelled assumption (see ``INFERRED_REGIONS``). It is never treated as
confirmed.

What this buys us
-----------------
It explains a real limitation: several distinct country codes live in the same
cluster, so "which cluster does this UID live in" and "which exact region code
should we record" are two different questions. The first can sometimes be
answered by probing; the second often cannot. See ``docs/REGION-DETECTION.md``.
"""

from __future__ import annotations

from enum import Enum


class RegionGroup(str, Enum):
    """Server cluster a region code belongs to, per third-party docs."""

    #: ``clientbp.ggblueshark.com`` — Southeast Asia, Middle East, Europe, CIS.
    BLUESHARK = "blueshark"
    #: ``client.ind.freefiremobile.com`` — India only.
    IND = "ind"
    #: ``client.us.freefiremobile.com`` — Brazil, US, North America, LATAM.
    US = "us"
    #: Not mapped by any source we could verify.
    DESCONOCIDO = "desconocido"


#: Evidence level attached to every claim in this module.
EVIDENCE = "terceros-no-verificado"

#: Region codes whose cluster is our own inference, not a documented claim.
#: ``SAC`` is in our allowlist but no source we read places it in a cluster.
INFERRED_REGIONS = frozenset({"SAC"})

#: region code -> cluster, per the source quoted in the module docstring.
REGION_TO_GROUP: dict[str, RegionGroup] = {
    # blueshark cluster
    "SG": RegionGroup.BLUESHARK,
    "ID": RegionGroup.BLUESHARK,
    "ME": RegionGroup.BLUESHARK,
    "VN": RegionGroup.BLUESHARK,
    "TH": RegionGroup.BLUESHARK,
    "CIS": RegionGroup.BLUESHARK,
    "EU": RegionGroup.BLUESHARK,
    "TW": RegionGroup.BLUESHARK,
    "MY": RegionGroup.BLUESHARK,
    "PK": RegionGroup.BLUESHARK,
    "BD": RegionGroup.BLUESHARK,
    # india cluster
    "IND": RegionGroup.IND,
    # us cluster (SAC is inferred, see INFERRED_REGIONS)
    "BR": RegionGroup.US,
    "US": RegionGroup.US,
    "NA": RegionGroup.US,
    "LATAM": RegionGroup.US,
    "SAC": RegionGroup.US,
}


def group_of(region: str) -> RegionGroup:
    """Cluster for ``region`` (uppercase), or ``DESCONOCIDO`` if unmapped."""
    return REGION_TO_GROUP.get((region or "").strip().upper(), RegionGroup.DESCONOCIDO)


def regions_in_group(group: RegionGroup) -> tuple[str, ...]:
    """All region codes documented for a cluster, sorted for stable output."""
    return tuple(sorted(r for r, g in REGION_TO_GROUP.items() if g is group))


def group_is_ambiguous(group: RegionGroup) -> bool:
    """True when a cluster holds more than one region code.

    When a probe can only tell us the cluster, and the cluster holds several
    codes, the exact region code remains undetermined. That is the normal case
    for the US cluster, which covers BR/US/NA/LATAM/SAC.
    """
    return len(regions_in_group(group)) > 1
