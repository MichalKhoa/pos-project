"""Seller identity rules (audit M1, M7): one validator for the settings save and the EET send.

Each *_problem function returns a Czech message for the cashier, or None when the value is valid.
The EET formats follow docs/eet_docs/EETXMLSchema.xsd.
"""
import re
from typing import Any, Dict, Optional, Tuple

_EET_TEXT = r"[0-9a-zA-Z.,:;/#\-_ ]"


def ico_problem(ico: Optional[str]) -> Optional[str]:
    """IČO: 8 digits, the last one is the mod-11 check digit."""
    ico = ico or ""
    if not re.fullmatch(r"[0-9]{8}", ico):
        return "IČO musí mít 8 číslic."
    total = sum(int(d) * w for d, w in zip(ico[:7], range(8, 1, -1)))
    if (11 - total % 11) % 10 != int(ico[7]):
        return "IČO má chybnou kontrolní číslici."
    return None


def dic_problem(dic: Optional[str]) -> Optional[str]:
    if not re.fullmatch(r"CZ[0-9]{8,10}", dic or ""):
        return "DIČ musí mít tvar CZ a 8 až 10 číslic."
    return None


def dic_ico_problem(ico: Optional[str], dic: Optional[str]) -> Optional[str]:
    """A company DIČ (CZ + 8 digits) is CZ + its IČO. A 9 or 10 digit DIČ is a birth number."""
    if re.fullmatch(r"CZ[0-9]{8}", dic or "") and dic[2:] != (ico or ""):
        return "DIČ nepatří k zadanému IČO."
    return None


def id_provozovny_problem(value: Optional[str]) -> Optional[str]:
    if not re.fullmatch(r"[1-9][0-9]{0,8}", value or ""):
        return "Číslo provozovny musí být celé číslo 1 až 999999999 bez úvodní nuly."
    return None


def id_pokl_problem(value: Optional[str]) -> Optional[str]:
    if not re.fullmatch(f"{_EET_TEXT}{{1,20}}", value or ""):
        return "Označení pokladny: 1 až 20 znaků z 0-9 a-z A-Z . , : ; / # - _ a mezery."
    return None


def porad_cis_problem(value: Optional[str]) -> Optional[str]:
    if not re.fullmatch(f"{_EET_TEXT}{{1,25}}", value or ""):
        return "Číslo účtenky: 1 až 25 znaků z 0-9 a-z A-Z . , : ; / # - _ a mezery."
    return None


def eet_identity_problem(dic: Optional[str], id_provozovny: Optional[str],
                         id_pokl: Optional[str]) -> Optional[str]:
    """The identity fields an EET message carries. Returns the first problem, or None."""
    return dic_problem(dic) or id_provozovny_problem(id_provozovny) or id_pokl_problem(id_pokl)


# Settings keys (camelCase, as both save paths receive them) and their store_config columns
IDENTITY_FIELDS = {
    "ico": "ico",
    "dic": "dic",
    "eetEnabled": "eet_enabled",
    "idProvozovny": "id_provozovny",
    "idPokl": "id_pokl",
}


def _norm(key: str, value: Any) -> Any:
    return bool(value) if key == "eetEnabled" else (value or "")


def settings_identity_problem(config, sent: Dict[str, Any]) -> Optional[Tuple[str, str]]:
    """Checks the seller identity a settings save would leave, as (field, message).

    sent holds the camelCase keys the client sent; None means not sent. The identity is checked
    only when the save changes one of its fields, so a save of other settings is never blocked
    by an identity stored before these rules existed.
    """
    current = {k: _norm(k, getattr(config, col, None)) for k, col in IDENTITY_FIELDS.items()}
    changed = {k: _norm(k, v) for k, v in sent.items()
               if k in IDENTITY_FIELDS and v is not None and _norm(k, v) != current[k]}
    if not changed:
        return None
    new = {**current, **changed}

    if p := ico_problem(new["ico"]):
        return "ico", p
    if new["dic"] or new["eetEnabled"]:
        if p := dic_problem(new["dic"]):
            return "dic", p
    # The match is checked only when the DIČ changes: the React form saves one field at a time,
    # so an IČO and a DIČ corrected together arrive in two saves, the IČO first.
    if "dic" in changed and (p := dic_ico_problem(new["ico"], new["dic"])):
        return "dic", p
    if new["eetEnabled"]:
        if p := id_provozovny_problem(new["idProvozovny"]):
            return "idProvozovny", p
        if p := id_pokl_problem(new["idPokl"]):
            return "idPokl", p
    return None
