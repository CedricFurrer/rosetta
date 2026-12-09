from __future__ import annotations

from collections.abc import Iterable, Sequence

import numpy as np
import pandas as pd
import scipy.sparse as sp
from scipy.sparse.linalg import splu

import bw2calc as bc
import bw2data as bd


def _characterization_vector(lca: bc.LCA, method: tuple) -> np.ndarray:
    """Return the characterization factors of ``method`` aligned to the biosphere rows."""
    lca.switch_method(method)
    return np.asarray(lca.characterization_matrix.diagonal(), dtype=np.float64)


def _solve_transposed(technosphere: sp.spmatrix, rhs: np.ndarray) -> np.ndarray:
    """Solve Aᵀ·Y = RHS for a dense, multi-column RHS with a single factorization."""
    try:
        import pypardiso  # optional, usually the fastest on Intel/AMD

        return np.asarray(
            pypardiso.spsolve(sp.csr_matrix(technosphere.T), rhs), dtype=np.float64
        ).reshape(rhs.shape)
    except ImportError:
        lu = splu(sp.csc_matrix(technosphere))  # factorize A once
        return lu.solve(rhs, trans="T")         # solve Aᵀ·Y = RHS for all columns


# Output column -> activity field in Brightway. Adapt the field names if your
# database stores them under different keys (e.g. "categories" instead of "category").
ACTIVITY_FIELDS: dict[str, str] = {
    "Activity_name": "name",
    "Activity_SimaPro_name": "simapro name",
    "Activity_category": "category",
    "Activity_unit": "unit",
    "Activity_location": "location",
}

COLUMNS: list[str] = [
    "Activity_database",
    "Activity_code",
    *ACTIVITY_FIELDS,
    "Activity_amount",
    "Score",
    "Method",
    "Method_unit",
]


def calculate_all_impacts(
    database: str,
    methods: Sequence[tuple] | None = None,
    activities: Iterable[tuple] | None = None,
    chunk_size: int = 256,
    activity_fields: dict[str, str] | None = None,
) -> pd.DataFrame:
    """Calculate LCIA scores for 1 unit of every activity × every method (long format).

    Parameters
    ----------
    database
        Name of the brightway2 database whose activities should be assessed.
        Linked background databases are loaded automatically.
    methods
        LCIA methods to evaluate. Defaults to all methods in ``bw.methods``.
    activities
        Optional subset of activity keys. Defaults to all activities of ``database``.
    chunk_size
        Number of methods solved simultaneously (limits memory: n_products × chunk_size floats).
    activity_fields
        Mapping output column -> activity field. Defaults to ``ACTIVITY_FIELDS``.

    Returns
    -------
    pd.DataFrame
        One row per (activity, method) with the columns in ``COLUMNS``
        (columns of ``activity_fields`` replace the default metadata columns).
    """
    activity_fields = ACTIVITY_FIELDS if activity_fields is None else activity_fields
    methods = list(bd.methods) if methods is None else [tuple(m) for m in methods]
    if not methods:
        raise ValueError("No LCIA methods given or registered in the current project.")
    missing = [m for m in methods if m not in bd.methods]
    if missing:
        raise KeyError(f"Methods not registered in project '{bd.projects.current}': {missing}")

    db = bd.Database(database)
    keys = [act.key for act in db] if activities is None else [tuple(k) for k in activities]
    if not keys:
        raise ValueError(f"No activities found in database '{database}'.")

    # One LCA object to build A and B (all linked databases included)
    lca = bc.LCA({keys[0]: 1}, methods[0])
    lca.lci(factorize=False)

    technosphere = lca.technosphere_matrix.tocsc()
    biosphere_t = sp.csr_matrix(lca.biosphere_matrix.T)  # n_activities × n_flows

    # Product row index of each requested activity (demand of 1 unit at that row)
    rows = np.fromiter((lca.product_dict[key] for key in keys), dtype=np.int64, count=len(keys))

    scores = np.empty((len(keys), len(methods)), dtype=np.float64)  # activities × methods
    for start in range(0, len(methods), chunk_size):
        block = methods[start : start + chunk_size]
        q = np.column_stack([_characterization_vector(lca, m) for m in block])  # n_flows × k
        rhs = np.asarray(biosphere_t @ q)                                         # n_activities × k
        y = _solve_transposed(technosphere, rhs)                                  # n_products × k
        scores[:, start : start + len(block)] = y[rows, :]

    # ---- Long format: activity-major, method-minor ---------------------------------
    n_act, n_meth = len(keys), len(methods)
    records = [bd.get_activity(key) for key in keys]

    activity_columns = {
        "Activity_database": [key[0] for key in keys],
        "Activity_code": [key[1] for key in keys],
    }
    for column, field in activity_fields.items():
        activity_columns[column] = [act.get(field) for act in records]

    method_series = pd.Series(methods, dtype=object)
    method_units = pd.Series([bd.methods[m].get("unit") for m in methods], dtype=object)

    data = {
        column: np.repeat(np.asarray(values, dtype=object), n_meth)
        for column, values in activity_columns.items()
    }
    data["Activity_amount"] = np.ones(n_act * n_meth, dtype=np.float64)
    data["Score"] = scores.ravel()  # row-major -> matches repeat/tile order
    data["Method"] = np.tile(method_series.to_numpy(), n_act)
    data["Method_unit"] = np.tile(method_units.to_numpy(), n_act)

    return pd.DataFrame(data)


# ======================================================================================
# Characterization factors
# ======================================================================================

# Output column -> biosphere flow field in Brightway. Adapt if your flows use other keys.
FLOW_FIELDS: dict[str, str] = {
    "Flow_name": "name",
    "Flow_SimaPro_name": "simapro name",
    "Flow_categories": "categories",
    "Flow_location": "location",
    "Flow_unit": "unit",
}

CF_COLUMNS: list[str] = [
    "Flow_database",
    "Flow_code",
    *FLOW_FIELDS,
    "Characterization_Factor",
    "Method",
    "Method_unit",
]


def extract_characterization_factors(
    methods: Sequence[tuple] | None = None,
    flow_fields: dict[str, str] | None = None,
    cf_location_overrides_flow: bool = True,
) -> pd.DataFrame:
    """Extract all characterization factors of the given methods (long format).

    Parameters
    ----------
    methods
        LCIA methods to extract. Defaults to all methods in ``bw.methods``.
    flow_fields
        Mapping output column -> flow field. Defaults to ``FLOW_FIELDS``.
    cf_location_overrides_flow
        Regionalized CFs are stored as ``(flow, cf, location)``. If True, that CF
        location is written to ``Flow_location`` (instead of the flow's own location).

    Returns
    -------
    pd.DataFrame
        One row per (characterization factor, method) with the columns in ``CF_COLUMNS``.
        CFs with an uncertainty distribution are reported with their static ``amount``.
        Flows that cannot be found in the project keep their key, metadata is ``None``.
    """
    flow_fields = FLOW_FIELDS if flow_fields is None else flow_fields
    methods = list(bd.methods) if methods is None else [tuple(m) for m in methods]
    if not methods:
        raise ValueError("No LCIA methods given or registered in the current project.")
    missing = [m for m in methods if m not in bd.methods]
    if missing:
        raise KeyError(f"Methods not registered in project '{bd.projects.current}': {missing}")

    reverse_mapping: dict[int, tuple] | None = None

    def to_key(flow) -> tuple:
        nonlocal reverse_mapping
        if isinstance(flow, (int, np.integer)):  # flow stored as integer mapping id
            if reverse_mapping is None:
                reverse_mapping = {v: k for k, v in bd.mapping.items()}
            return reverse_mapping[int(flow)]
        return tuple(flow)

    # ---- Read all CFs ----------------------------------------------------------------
    rows: list[tuple] = []  # (flow_key, cf, cf_location, method)
    for method in methods:
        for cf in bd.Method(method).load():
            amount = cf[1]["amount"] if isinstance(cf[1], dict) else cf[1]
            location = cf[2] if len(cf) > 2 else None
            rows.append((to_key(cf[0]), float(amount), location, method))

    # ---- Flow metadata: load each referenced database once ------------------------------
    flow_data: dict[tuple, dict] = {}
    for db_name in {key[0] for key, *_ in rows}:
        if db_name in bd.databases:
            flow_data.update(bd.Database(db_name).load())

    method_units = {m: bd.methods[m].get("unit") for m in methods}

    data: dict[str, list] = {column: [] for column in ("Flow_database", "Flow_code", *flow_fields)}
    for key, _, location, _ in rows:
        flow = flow_data.get(key, {})
        data["Flow_database"].append(key[0])
        data["Flow_code"].append(key[1])
        for column, field in flow_fields.items():
            value = flow.get(field)
            if (
                cf_location_overrides_flow
                and field == "location"
                and location is not None
            ):
                value = location
            data[column].append(value)

    data["Characterization_Factor"] = [cf for _, cf, _, _ in rows]
    data["Method"] = [method for *_, method in rows]
    data["Method_unit"] = [method_units[method] for *_, method in rows]

    return pd.DataFrame(data)
