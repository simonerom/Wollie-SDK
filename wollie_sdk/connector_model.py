"""Public connector/v1 syntax. Validation alone never authorizes a request."""
import hashlib
import json
import math
import re
from urllib.parse import urlsplit


def _check(condition, reason="Invalid connector"):
    if not condition:
        raise ValueError(reason)


def _fields(obj, names):
    _check(type(obj) is dict and obj.keys() == set(names.split()))


def _name(key):
    return (type(key) is str and re.fullmatch(r"[a-z][a-z0-9_]{0,20}", key)
            and "__" not in key and not key.endswith("_"))


def _url(value, *, origin=False):
    _check(type(value) is str and len(value) <= 512)
    host = r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}"
    path = "" if origin else r"(?:/[a-zA-Z0-9_-]+)+/?"
    _check(re.fullmatch("https://" + host + path, value))
    name = urlsplit(value).hostname
    _check(len(name) <= 253 and not name.endswith((".local", ".localhost", ".internal", ".lan", ".home.arpa")))
    return name


def _shape(spec, depth=0):
    _check(depth <= 5)
    if type(spec) is dict:
        _check(1 <= len(spec) <= 32)
        for key, child in spec.items():
            _check(type(key) is str and re.fullmatch("[a-zA-Z][a-zA-Z0-9_]{0,63}", key)
                   and key.lower() not in ("accesstoken", "refreshtoken", "access_token",
                                           "refresh_token", "authorization", "password", "id_token",
                                           "client_secret", "constructor", "prototype"))
            _shape(child, depth + 1)
    elif type(spec) is list:
        _check(len(spec) == 1)
        _shape(spec[0], depth + 1)
    else:
        _check(spec in ("text", "integer", "boolean", "number"))


def validate_connector(manifest):
    policy = manifest["connector"]
    _check(type(policy) is dict)
    _fields(policy, "contract provider version oauth routes" + (" changes" if "changes" in policy else ""))
    _check(policy["contract"] == "connector/v1" and _name(policy["provider"]))
    _check(type(policy["version"]) is str and
           re.fullmatch(r"(?:0|[1-9][0-9]{0,4})(?:\.(?:0|[1-9][0-9]{0,4})){2}", policy["version"]))
    auth = policy["oauth"]
    _fields(auth, "flow issuer authorize token redirect client_id scopes")
    _check(auth["flow"] == "code-pkce-s256")
    _url(auth["issuer"], origin=True)
    for field in ("authorize", "token", "redirect"):
        _url(auth[field])
    _check(len({auth["authorize"], auth["token"], auth["redirect"]}) == 3)
    _check(type(auth["client_id"]) is str and re.fullmatch("[a-zA-Z0-9._-]{1,160}", auth["client_id"]))
    scopes = auth["scopes"]
    _check(type(scopes) is list and 1 <= len(scopes) <= 12
           and all(type(s) is str and re.fullmatch("[a-zA-Z0-9._:/-]{1,120}", s) for s in scopes)
           and scopes == sorted(set(scopes)))
    routes = policy["routes"]
    _check(type(routes) is dict and 1 <= len(routes) <= 12 and all(_name(key) for key in routes))
    _check(manifest["reads"] == {key: {"operation": key} for key in routes})
    required, resources = set(), set()
    for spec in routes.values():
        _fields(spec, "url method scopes query result")
        resources.add(_url(spec["url"]))
        _check(spec["method"] == "GET" and spec["url"] not in (auth["token"], auth["authorize"], auth["redirect"]))
        needed = spec["scopes"]
        _check(type(needed) is list and needed and all(s in scopes for s in needed)
               and needed == sorted(set(needed)))
        required.update(needed)
        query = spec["query"]
        _check(type(query) is dict and len(query) <= 6)
        for key, kind in query.items():
            _check(_name(key) and key not in ("token", "access_token", "redirect", "callback", "method")
                   and kind in ("slug", "integer", "boolean"))
        _check(type(spec["result"]) is dict)
        _shape(spec["result"])
    if "changes" in policy:
        from . import change_model
        _check(type(manifest.get("tools")) is dict)
        change_model.validate(policy, manifest["tools"], resources, required)
    _check(required == set(scopes) and len(resources) == 1)


def pin(policy):
    """The operator compares these bytes against an independently reviewed document."""
    raw = json.dumps(policy, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    hosts = {_url(policy["oauth"]["token"])} | {_url(route["url"]) for route in policy["routes"].values()}
    return ":".join([hashlib.sha256(raw).hexdigest(), *sorted(hosts)])


def query(spec, body):
    _check(body.keys() == spec["query"].keys(), "invalid_fields")
    result = {}
    for key, kind in spec["query"].items():
        value = body[key]
        if kind == "slug":
            _check(type(value) is str and re.fullmatch(r"[a-zA-Z0-9_-]{1,100}", value), "invalid_fields")
        elif kind == "boolean":
            _check(type(value) is bool, "invalid_fields")
            value = "true" if value else "false"
        else:
            _check(kind == "integer" and type(value) is int and abs(value) <= 2**31 - 1, "invalid_fields")
        result[key] = str(value)
    return result


def project(spec, value):
    if type(spec) is dict:
        _check(type(value) is dict and spec.keys() <= value.keys() and "error" not in value, "invalid_object")
        return {key: project(child, value[key]) for key, child in spec.items()}
    if type(spec) is list:
        _check(type(value) is list and len(value) <= 500, "invalid_list")
        return [project(spec[0], row) for row in value]
    _check((spec == "text" and type(value) is str and len(value) <= 4096)
          or (spec == "integer" and type(value) is int and abs(value) < 2**53)
          or (spec == "number" and type(value) in (float, int) and abs(value) < 2**53 and math.isfinite(value))
          or (spec == "boolean" and type(value) is bool), "invalid_field")
    return value
