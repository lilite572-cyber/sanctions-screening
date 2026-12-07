"""Load the OFAC SDN list from its legacy CSV export.

Files (https://sanctionslistservice.ofac.treas.gov/api/PublicationPreview/exports/):

* ``SDN.CSV``: ent_num, SDN_Name, SDN_Type, Program, Title, Call_Sign,
  Vess_type, Tonnage, GRT, Vess_flag, Vess_owner, Remarks
* ``ALT.CSV``: ent_num, alt_num, alt_type (aka/fka/nka), alt_name, alt_remarks

Empty fields are the literal ``-0-``, the encoding is Latin-1, and the last
line is a DOS end-of-file byte (0x1A). Files may be gzip-compressed.
"""

from __future__ import annotations

import csv
import gzip
import io
import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import BinaryIO

from .normalize import NormalizedName, normalize_one

EMPTY = "-0-"
# Multiple programs come as "SDGT] [IRGC] [IFSR" (outer brackets stripped by OFAC).
_PROGRAM_SPLIT = re.compile(r"\s*[\[\];]+\s*")


@dataclass(frozen=True)
class ListName:
    """One searchable name: an entity's primary name or one of its aliases."""

    name_id: int
    entity_id: int
    raw: str
    kind: str  # "primary", "aka", "fka", "nka"
    norm: NormalizedName


@dataclass
class Entity:
    entity_id: int
    name: str
    sdn_type: str  # "individual", "entity", "vessel", "aircraft"
    programs: list[str]
    remarks: str = ""
    names: list[ListName] = field(default_factory=list)


def _open_bytes(path: Path) -> BinaryIO:
    return gzip.open(path, "rb") if path.suffix == ".gz" else path.open("rb")


def _field(value: str) -> str:
    value = value.strip()
    return "" if value == EMPTY else value


def _rows(path: Path) -> Iterator[list[str]]:
    with _open_bytes(path) as raw, io.TextIOWrapper(raw, encoding="latin-1", newline="") as fh:
        for row in csv.reader(fh):
            if len(row) < 4 or not row[0].strip().isdigit():
                continue  # EOF marker, blank lines
            yield row


def load(sdn_path: Path, alt_path: Path | None = None) -> list[Entity]:
    entities: dict[int, Entity] = {}
    names: list[ListName] = []

    def add_name(entity: Entity, raw: str, kind: str) -> None:
        norm = normalize_one(raw)
        if norm is None:
            return
        ln = ListName(len(names), entity.entity_id, raw, kind, norm)
        names.append(ln)
        entity.names.append(ln)

    for row in _rows(sdn_path):
        ent_id = int(row[0])
        sdn_type = _field(row[2]) or "entity"
        programs = [p for p in _PROGRAM_SPLIT.split(_field(row[3])) if p]
        remarks = _field(row[11]) if len(row) > 11 else ""
        entity = Entity(ent_id, _field(row[1]), sdn_type, programs, remarks)
        entities[ent_id] = entity
        add_name(entity, entity.name, "primary")

    if alt_path is not None:
        for row in _rows(alt_path):
            entity = entities.get(int(row[0]))
            if entity is not None and _field(row[3]):
                add_name(entity, _field(row[3]), _field(row[2]).lower() or "aka")

    return list(entities.values())


def all_names(entities: list[Entity]) -> list[ListName]:
    names = [n for e in entities for n in e.names]
    names.sort(key=lambda n: n.name_id)
    return names


DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "ofac"


def load_snapshot(data_dir: Path = DATA_DIR) -> list[Entity]:
    """The list snapshot committed to the repository (see data/ofac/SNAPSHOT.md)."""
    return load(data_dir / "SDN.CSV.gz", data_dir / "ALT.CSV.gz")
