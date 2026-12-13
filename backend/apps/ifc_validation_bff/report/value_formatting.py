from __future__ import annotations

import json
import re

from apps.ifc_validation_models.outcome_limits import is_shortened, limit_outcome_value
from apps.ifc_validation_models.settings import OUTCOME_MAX_FIELD_CHARS, OUTCOME_MAX_LIST_ITEMS

from ..datamodel.report import (
    AlignmentMeasurement, AllowedValues, AttributeValue, EntityCount, EntityReference,
    GuidCharacters, GuidLength, InstanceReference, JSONValue, GherkinValue, Omitted,
    SchemaIdentifier, UnrecognizedValue,
)

# The step of the gherkin rules on entities that must be absent (IFC102, IFC430, IFC431), which
# is stored as the expected value: "There must be less than 1 instance(s) of .IfcFace. ^excluding subtypes^"
INSTANCE_COUNT_STEP = re.compile(r"There must be .+ instance\(s\) of \..+\. \^(?:in|ex)cluding subtypes\^")
INSTANCE = re.compile(r"(Ifc\w+)\(#\d+\)")


def shorten_for_view(value: JSONValue) -> JSONValue:
    """
    Apply the storage limits to a value that is shown. Outcomes stored before those limits
    existed are kept complete in the database, and can hold megabytes.
    """
    return limit_outcome_value(value, OUTCOME_MAX_LIST_ITEMS, OUTCOME_MAX_FIELD_CHARS, reason="in this view")


def reports_instance_count(expected: JSONValue) -> bool:
    """Is this the expected value of a check that reports an entity type with a count?"""
    return isinstance(expected, str) and bool(INSTANCE_COUNT_STEP.fullmatch(expected))


def coerce_to_text(value: JSONValue) -> str:
    if not (isinstance(value, (tuple, list)) or value):
        return ""
    value = shorten_for_view(value)
    return value if isinstance(value, str) else as_json(value)


def as_json(value: JSONValue) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def interpret_rule_value(value: JSONValue, *, count_instances: bool = False) -> GherkinValue:
    """
    Interpret a structured JSON value in the expected/observed columns into a corresponding dataclass for rendering in the templates.

    With `count_instances`, a list of instances of one entity type is summarised as that type with
    a count: the form in which the checks on absent entities report since they stopped listing every instance.
    """
    if not (isinstance(value, (tuple, list)) or value):
        return None
    if isinstance(value, (int, float, bool)):
        return value
    if isinstance(value, str):
        return shorten_for_view(value)
    counted = entity_count(value, count_instances)
    if counted is not None:
        return counted
    shown = shorten_for_view(value)
    if isinstance(shown, dict):
        match shown:
            case {"invalid_guid_chars": chars, "expected_or_observed": side}:
                chars = ",".join(map(str, chars)) if isinstance(chars, list) else str(chars)
                return GuidCharacters(chars, side == "expected", shown.get("inst"))
            case {"length": int(length), "expected_or_observed": side}:
                return GuidLength(length, side == "expected", shown.get("inst"))
            case {"value": list(items)}:
                return UnrecognizedValue(as_json(items), omitted(value, shown, "value"))
            case {"value": inner}:
                return AttributeValue(inner) if isinstance(inner, (str, int, float, bool)) else interpret_rule_value(inner)
            case {"instance": str(description)}:
                return InstanceReference(description)
            case {"entity": str(name)}:
                return EntityReference(name.split("(#")[0])
            case {"oneOf": list(choices)}:
                return AllowedValues(tuple(map(str, choices)), shown.get("context"), omitted(value, shown, "oneOf"))
            case {"schema_identifier": str(identifier)}:
                return SchemaIdentifier(tuple(identifier.split("\n")))
            case {"num_digits": int(digits)}:
                return measurement(shown, digits)
    return UnrecognizedValue(as_json(shown))


def omitted(stored: JSONValue, shown: dict, key: str) -> Omitted | None:
    """How many items of the list under `key` are not shown, going by the total next to it."""
    total = shown.get("total")
    missing = total - len(shown[key]) if isinstance(total, int) and not isinstance(total, bool) else 0
    # A total in the stored value means the list was cut when it was stored.
    return Omitted(missing, isinstance(stored, dict) and "total" not in stored) if missing > 0 else None


def entity_count(value: JSONValue, count_instances: bool) -> EntityCount | None:
    """Recognise an entity type with the number of its instances, in the stored forms."""
    match value:
        case {"entity": str(name), "count": int(count)} if not isinstance(count, bool):
            return EntityCount(name, count)
        case {"value": [str(), *_] as items} if count_instances:
            # stored before these checks reported a count: every instance of the type is listed
            types = set(map(instance_type, items))
            if len(types) == 1 and None not in types:
                total = value.get("total")  # there when the list was cut when stored
                return EntityCount(types.pop(), total if isinstance(total, int) and total > len(items) else len(items))
    return None


def instance_type(item: JSONValue) -> str | None:
    """'IfcFace' for 'IfcFace(#12)'; None for anything that is not such an instance."""
    found = INSTANCE.fullmatch(item) if isinstance(item, str) else None
    return found[1] if found else None


def legacy_json_value(value: JSONValue, *, count_instances: bool = False) -> JSONValue:
    """
    The value for the JSON report of the React frontend, which formats the stored forms itself.

    Shortened like `interpret_rule_value()`: an entity type with a count is sent in the stored
    form, also when it is derived from an old list of instances, and a list that is cut ends
    with one more item that says how many are left out.
    """
    counted = entity_count(value, count_instances)
    if counted:
        return {"entity": counted.name, "count": counted.count}
    shown = shorten_for_view(value)
    if isinstance(shown, dict):
        for key in ("value", "oneOf"):
            missing = omitted(value, shown, key) if isinstance(shown.get(key), list) else None
            if missing:
                shown = {name: item for name, item in shown.items() if name != "total"} | {key: [*shown[key], missing.text]}
    return shown


def split_syntax_message(message: str, has_position: bool) -> tuple[str, str]:
    """The diagnosis and the source excerpt of a syntax message, both shortened for display."""
    lines = message.split("\n")
    # The last two lines are the source line and the caret below it. A message that was
    # shortened when stored ends inside the source line: there is no caret line any more.
    excerpt_from = -1 if has_position and len(lines) > 1 and is_shortened(lines[-1]) else -2
    # A caret beyond the part of the source line that is shown points at nothing.
    excerpt = [line for line in lines[excerpt_from:] if len(line) <= OUTCOME_MAX_FIELD_CHARS or line.strip() != "^"]
    return shorten_for_view("\n".join(lines[:excerpt_from])), "\n".join(map(shorten_for_view, excerpt))


def legacy_syntax_message(message: str, has_position: bool) -> str:
    """The same message for the React frontend, which takes its last two lines as the source excerpt."""
    diagnosis, excerpt = split_syntax_message(message, has_position)
    shown = "\n".join(filter(None, (diagnosis, excerpt)))
    return shown + "\n" if diagnosis and "\n" not in excerpt else shown


def measurement(value: dict[str, JSONValue], digits: int) -> AlignmentMeasurement:
    context = value.get("context") or ""
    label = f"{context[:1].upper()}{context[1:]} :" if context else "One of:"
    reported = value.get("expected") or value.get("observed")
    if isinstance(reported, list):
        display = "".join(map(str, reported))
        if label == "Position :":
            display = f"({reported[0]}, {reported[1]})"
    else:
        try:
            display = re.sub(r"e([+-])0+(\d+)$", r"e\1\2", f"{float(reported):.{digits}e}")
        except (TypeError, ValueError):
            display = str(reported)
    details = value.get("continuity_details")
    if not isinstance(details, dict):
        return AlignmentMeasurement(f"{label} {display}", ())

    def endpoint(segment: str, point: str, direction: str, prefix: str) -> tuple[str, ...]:
        coordinates = details.get(point) or (None, None)
        lines = (f"{prefix} {details.get(segment)}", f"Coords: ({coordinates[0]}, {coordinates[1]})")
        direction_label = "Tangent Direction" if "direction" in context else "Gradient" if "gradient" in context else None
        return (*lines, f"{direction_label}: {details.get(direction)}") if direction_label else lines

    return AlignmentMeasurement(f"{label} {display}", (
        *endpoint("segment_to_analyze", "current_end_point", "current_end_direction", "at end of"),
        *endpoint("following_segment", "following_start_point", "following_start_direction", "and start of"),
    ))


def pretty_file_size(size: int) -> str:
    amount = size / 1024
    units = iter(("kB", "MB", "GB", "TB"))
    unit = next(units)
    while amount > 1024:
        amount /= 1024
        unit = next(units, "TB")
    return f"{max(amount, 0.01):.2f} {unit}"


def outer_whitespace(value: str | None) -> str:
    return re.sub(r"^\s+|\s+$", lambda match: "□" * len(match[0]), value or "")


def truncate(value: str, limit: int = 64) -> str:
    return value[:limit - 3] + "..." if len(value) > limit else value
