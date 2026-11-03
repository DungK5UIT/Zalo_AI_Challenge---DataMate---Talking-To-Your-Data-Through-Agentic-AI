"""Typed, serializable question meaning. Concrete values never enter skeleton hashes."""
from dataclasses import asdict, dataclass, field
from hashlib import sha256
import json


def digest(value):
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                             separators=(",", ":"), allow_nan=False).encode()).hexdigest()


@dataclass(frozen=True)
class Period:
    kind: str = "this_month"
    args: tuple = ()


@dataclass(frozen=True)
class Filter:
    field: str
    values: tuple
    op: str = "in"


@dataclass(frozen=True)
class Exclusion:
    predicate: Filter
    scope: str = "whole"


@dataclass(frozen=True)
class IR:
    metric: str
    period: Period = field(default_factory=Period)
    aggregation: str = "total"
    filters: tuple[Filter, ...] = ()
    exclusions: tuple[Exclusion, ...] = ()
    output_shape: str = "number"
    group_by: str | None = None
    k: int = 1
    mean_per: str | None = None
    comparison: Period | None = None
    denominator_filters: tuple[Filter, ...] = ()
    threshold_op: str | None = None
    threshold: float | None = None
    unit: str | None = None
    tie_rule: str = "code_ascending"
    cohort: Period | None = None

    def to_dict(self):
        return asdict(self)

    def canonical(self):
        v = self.to_dict()
        def filters(xs):
            for f in xs:
                f["values"] = sorted(set(f["values"]), key=lambda x: json.dumps(x, ensure_ascii=False))
            return sorted(xs, key=lambda x: json.dumps(x, sort_keys=True, ensure_ascii=False))
        for name in ("filters", "denominator_filters"):
            v[name] = filters(list(v[name]))
        for e in v["exclusions"]:
            e["predicate"] = filters([e["predicate"]])[0]
        v["exclusions"] = sorted(v["exclusions"], key=lambda x: json.dumps(x, sort_keys=True, ensure_ascii=False))
        return v

    def to_json(self):
        return json.dumps(self.to_dict(), ensure_ascii=False, sort_keys=True, allow_nan=False)

    @classmethod
    def from_dict(cls, value):
        v = dict(value)
        for name in ("period", "comparison", "cohort"):
            if v.get(name) is not None:
                v[name] = Period(v[name]["kind"], tuple(v[name].get("args", ())))
        for name in ("filters", "denominator_filters"):
            v[name] = tuple(Filter(x["field"], tuple(x["values"]), x.get("op", "in"))
                            for x in v.get(name, ()))
        v["exclusions"] = tuple(Exclusion(Filter(x["predicate"]["field"],
            tuple(x["predicate"]["values"]), x["predicate"].get("op", "in")), x["scope"])
            for x in v.get("exclusions", ()))
        return cls(**v)

    @property
    def ir_hash(self):
        return digest(self.canonical())

    @property
    def skeleton_hash(self):
        v = self.canonical()
        for name in ("period", "comparison", "cohort"):
            if v[name]:
                v[name]["args"] = ["VALUE"] * len(v[name]["args"])
        for f in [*v["filters"], *v["denominator_filters"],
                  *(e["predicate"] for e in v["exclusions"])]:
            f["values"] = ["VALUE"] * len(f["values"])
        v["k"] = "VALUE"
        if v["threshold"] is not None:
            v["threshold"] = "VALUE"
        if v["unit"] is not None:
            v["unit"] = "UNIT"
        return digest(v)

    @property
    def family(self):
        return f"{self.metric}/{self.aggregation}/{self.group_by or '-'}"
