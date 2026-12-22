"""Flatten a JSON-stat 2.0 dataset into long-format rows, one row per cell."""

import itertools
import math
from typing import Any


def _ordered_categories(dimension: dict[str, Any]) -> list[tuple[str, str]]:
    category = dimension["category"]
    index = category.get("index")
    labels = category.get("label", {})
    if index is None:
        codes = list(labels)
    elif isinstance(index, list):
        codes = index
    else:
        codes = sorted(index, key=index.__getitem__)
    return [(code, labels.get(code, code)) for code in codes]


def _cell(container: Any, position: int) -> Any:
    """Values and statuses may be a list, a sparse dict keyed by position, or one value for all cells."""
    if container is None:
        return None
    if isinstance(container, list):
        return container[position]
    if isinstance(container, dict):
        return container.get(str(position))
    return container


def flatten(dataset: dict[str, Any]) -> list[dict[str, Any]]:
    """Return one dict per cell: `<dim>` (code) and `<dim>_label` per dimension, plus `value` and `status`.

    Cells are in JSON-stat row-major order (last dimension varies fastest), which is the order
    `itertools.product` yields. Missing or confidential cells have `value` None and a status such as
    "." or "..." from the publisher.
    """
    dims = dataset["id"]
    sizes = dataset["size"]
    categories = [_ordered_categories(dataset["dimension"][dim]) for dim in dims]
    for dim, size, cats in zip(dims, sizes, categories, strict=True):
        if len(cats) != size:
            raise ValueError(f"Dimension {dim!r} has {len(cats)} categories but size says {size}")

    values = dataset.get("value")
    statuses = dataset.get("status")
    if isinstance(values, list) and len(values) != math.prod(sizes):
        raise ValueError(f"Expected {math.prod(sizes)} values, got {len(values)}")

    rows = []
    for position, combo in enumerate(itertools.product(*categories)):
        row: dict[str, Any] = {}
        for dim, (code, label) in zip(dims, combo, strict=True):
            row[dim] = code
            row[f"{dim}_label"] = label
        value = _cell(values, position)
        row["value"] = float(value) if value is not None else None
        row["status"] = _cell(statuses, position)
        rows.append(row)
    return rows
