"""Check workflow/v1 upgrades without executing or rewriting app data."""
from .workflow import Invalid, validate


class Incompatible(Invalid):
    """Stable reason code for the host and developer tools."""


def compare(current, candidate):
    """Only additive changes are safe across all existing v1 records."""
    validate(current)
    validate(candidate)
    if any(current[k] != candidate[k] for k in ("repository", "id")):
        raise Incompatible("identity")
    if tuple(map(int, candidate["version"].split("."))) <= tuple(map(int, current["version"].split("."))):
        raise Incompatible("version")
    before, after = current["states"], candidate["states"]
    priorities = candidate["priorities"]
    if current["initial"] != candidate["initial"] or not current["priorities"].keys() <= priorities.keys():
        raise Incompatible("schema")
    transitions = []
    for key, state in before.items():
        new = after.get(key)
        if not new or new["closed"] != state["closed"] or not set(state["next"]) <= set(new["next"]):
            raise Incompatible("schema")
        transitions.extend([new["label"], after[target]["label"]] for target in new["next"]
                           if target not in state["next"] and target in before)
    return {
        "states": [s["label"] for k, s in after.items() if k not in before],
        "priorities": [label for k, label in priorities.items() if k not in current["priorities"]],
        "transitions": transitions,
        "renamed": [[s["label"], after[k]["label"]] for k, s in before.items()
                    if after[k]["label"] != s["label"]] + [
            [label, priorities[k]] for k, label in current["priorities"].items() if priorities[k] != label],
    }
