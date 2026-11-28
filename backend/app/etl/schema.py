import codecs
import unicodedata
from difflib import SequenceMatcher

from app.etl.errors import ETLError
from app.etl.source import HEADER, RETAINED

SOURCE_FIELDS = {target: source for source, target in RETAINED.items()}
SOURCE_FIELDS["parent_company_country"] = "TARA_FIRMA_MAMA"
BASE_SCHEMA = {"columns": list(HEADER), "separator": "^", "encoding": "utf-8-sig"}
ALIASES = {
    "cui": ("Cod fiscal", "CIF", "Cod unic de înregistrare"),
    "name": ("Denumire_Firma", "Nume firmă"),
    "registration": ("Număr de înmatriculare", "Nr înmatriculare"),
    "registration_date": ("Dată înregistrare",),
    "legal_form": ("Formă legală",),
    "county": ("Județ",),
    "locality": ("Localitate",),
    "parent_company_country": ("Țara societății mamă",),
}
SEPARATORS = ("^", ";", ",", "\t", "|")
MAX_HEADER = 8192


def normalize(name):
    return "".join(char for char in unicodedata.normalize("NFKD", name.lower()) if char.isalnum())


def text_encoding(encoding):
    return "utf-16" if encoding in {"utf-16-le", "utf-16-be"} else encoding


def inspect_schema(path, previous):
    with path.open("rb") as handle:
        prefix = handle.read(4)
    encoding = "utf-8"
    for bom, name in (
        (codecs.BOM_UTF32_LE, None),
        (codecs.BOM_UTF32_BE, None),
        (codecs.BOM_UTF8, "utf-8-sig"),
        (codecs.BOM_UTF16_LE, "utf-16-le"),
        (codecs.BOM_UTF16_BE, "utf-16-be"),
    ):
        if prefix.startswith(bom):
            if name is None:
                raise ETLError("encoding_invalid")
            encoding = name
            break
    try:
        with path.open(encoding=text_encoding(encoding), newline="") as handle:
            line = handle.readline(MAX_HEADER).rstrip("\r\n")
    except UnicodeError:
        raise ETLError("encoding_invalid") from None
    known = {normalize(name) for name in (*HEADER, *previous["columns"])}
    known.update(normalize(name) for aliases in ALIASES.values() for name in aliases)
    possible = []
    for separator in SEPARATORS:
        columns = line.split(separator)
        # Require recognizable header labels before persisting anything from the source.
        if sum(normalize(name) in known for name in set(columns)) < 2:
            continue
        if all(
            0 < len(name) <= 100
            and any(char.isalpha() for char in name)
            and all(char.isalnum() or char in " _.-()/+" for char in name)
            for name in columns
        ):
            possible.append({"columns": columns, "separator": separator, "encoding": encoding})
    if len(line) >= MAX_HEADER - 2 or len(possible) != 1:
        raise ETLError("schema_unrecognized")
    if len(set(possible[0]["columns"])) != len(possible[0]["columns"]):
        raise ETLError("schema_duplicate_columns")
    return possible[0]


def suggest_mapping(columns, previous_mapping):
    mapping = dict.fromkeys(SOURCE_FIELDS)
    candidates = {}
    available = list(columns)
    for field, previous in previous_mapping.items():
        if previous in available:
            mapping[field] = previous
            available.remove(previous)

    # Reserve all strong candidates before letting fuzzy matches compete for columns.
    for field, source in SOURCE_FIELDS.items():
        if mapping[field] is not None:
            continue
        names = {normalize(name) for name in (field, source, *ALIASES.get(field, ()))}
        if previous_mapping.get(field):
            names.add(normalize(previous_mapping[field]))
        candidates[field] = [name for name in available if normalize(name) in names]

    reserved = {name for names in candidates.values() for name in names}
    for field, names in candidates.items():
        if names:
            continue
        reference = normalize(previous_mapping.get(field) or SOURCE_FIELDS[field])
        candidates[field] = similar_columns(
            reference, [name for name in available if name not in reserved]
        )

    for field, names in candidates.items():
        if len(names) == 1 and sum(names[0] in offered for offered in candidates.values()) == 1:
            mapping[field] = names[0]
    return mapping, candidates


def similar_columns(reference, columns):
    ranked = sorted(
        ((SequenceMatcher(None, reference, normalize(name)).ratio(), name) for name in columns),
        reverse=True,
    )
    return [name for score, name in ranked if score >= 0.80 and ranked[0][0] - score < 0.10]


def schema_changes(previous, current, previous_mapping, mapping):
    old, new = previous["columns"], current["columns"]
    removed_names = [name for name in old if name not in new]
    added_names = [name for name in new if name not in old]
    renamed = [
        {"from": previous_mapping[field], "to": name}
        for field, name in mapping.items()
        if name in added_names and previous_mapping[field] in removed_names
    ]
    renamed_from = {item["from"] for item in renamed}
    renamed_to = {item["to"] for item in renamed}
    remaining_old = [name for name in removed_names if name not in renamed_from]
    remaining_new = [name for name in added_names if name not in renamed_to]
    for name in remaining_old:
        matches = similar_columns(normalize(name), remaining_new)
        if len(matches) == 1 and similar_columns(normalize(matches[0]), remaining_old) == [name]:
            renamed.append({"from": name, "to": matches[0]})
    return {
        "added": [name for name in added_names if not any(item["to"] == name for item in renamed)],
        "removed": [
            name for name in removed_names if not any(item["from"] == name for item in renamed)
        ],
        "renamed": renamed,
        "reordered": [name for name in old if name in new] != [name for name in new if name in old],
        **{
            key: {"from": previous[key], "to": current[key]}
            for key in ("separator", "encoding")
            if previous[key] != current[key]
        },
    }


def validate_mapping(mapping, columns, *, complete=False):
    if set(mapping) != set(SOURCE_FIELDS):
        raise ETLError("invalid_mapping_fields")
    names = [name for name in mapping.values() if name is not None]
    if len(names) != len(set(names)) or any(name not in columns for name in names):
        raise ETLError("invalid_mapping_columns")
    if complete and len(names) != len(SOURCE_FIELDS):
        raise ETLError("required_mapping_unresolved")
