from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import randonneur as rn
from randonneur.licenses import LICENSES

DEFAULT_NAME = "simapro-agrifood-ecoinvent-3.11-cutoff"
SOURCE_PREFIX = "FROM_"
TARGET_PREFIX = "TO_"
DEFAULT_SOURCE_COLUMNS = ["FROM_SimaPro_name", "FROM_unit"]

DEFAULT_CONTRIBUTORS = [
    {
        "title": "Cédric Furrer (Agroscope)",
        "roles": ["author", "wrangler"],
        "path": "https://www.agroscope.admin.ch/",
    }
]


@dataclass(frozen=True)
class FieldMap:
    """Excel column -> edge attribute, for the source and the target side."""

    source: dict[str, str]
    target: dict[str, str]

    @property
    def source_columns(self) -> list[str]:
        return list(self.source)

    @property
    def target_columns(self) -> list[str]:
        return list(self.target)

    def mapping_labels(self, side: str) -> dict:
        columns = self.source if side == "source" else self.target
        return {
            "expression language": "Excel column",
            "labels": {attribute: column for column, attribute in columns.items()},
        }

    def source_dict(self, values: tuple) -> dict:
        return {self.source[c]: to_python(v) for c, v in zip(self.source_columns, values)}

    def target_dict(self, values: tuple) -> dict:
        # Empty cells are left out so they don't overwrite edge attributes with NaN
        return {
            self.target[c]: to_python(v)
            for c, v in zip(self.target_columns, values)
            if not pd.isna(v)
        }


def to_python(value):
    """numpy scalars -> plain Python types for JSON."""
    return value.item() if hasattr(value, "item") else value


def resolve_column(df: pd.DataFrame, column: str) -> str:
    """Exact match first, then case-insensitive (FROM_SimaPro_name finds FROM_simapro_name)."""
    if column in df.columns:
        return column
    matches = [c for c in df.columns if str(c).lower() == column.lower()]
    if len(matches) == 1:
        return matches[0]
    available = [c for c in df.columns if str(c).startswith(SOURCE_PREFIX)]
    raise KeyError(
        f"Column '{column}' not found in mapping file (also not case-insensitively). "
        f"Available source columns: {available}"
    )


def build_field_map(
    df: pd.DataFrame,
    source_columns: list[str] | None = None,
    source_renames: dict[str, str] | None = None,
    target_renames: dict[str, str] | None = None,
) -> FieldMap:
    source_columns = source_columns or DEFAULT_SOURCE_COLUMNS
    source_renames = source_renames or {}
    unknown = set(source_renames).difference(source_columns)
    if unknown:
        raise KeyError(f"source_renames refers to columns not in source_columns: {sorted(unknown)}")
    # Attribute name follows the spelling you pass (FROM_SimaPro_name -> SimaPro_name),
    # even if the Excel column differs in case (FROM_simapro_name).
    source = {
        resolve_column(df, column): source_renames.get(column, column.removeprefix(SOURCE_PREFIX))
        for column in source_columns
    }
    if len(set(source.values())) < len(source):
        raise ValueError(f"Two source columns map to the same edge attribute: {source}")

    target_columns = [c for c in df.columns if str(c).startswith(TARGET_PREFIX)]
    if not target_columns:
        raise KeyError(f"No columns starting with '{TARGET_PREFIX}' in mapping file")
    renames = target_renames or {}
    unknown = set(renames).difference(target_columns)
    if unknown:
        raise KeyError(f"target_renames refers to unknown columns: {sorted(unknown)}")
    target = {c: renames.get(c, c.removeprefix(TARGET_PREFIX)) for c in target_columns}
    if len(set(target.values())) < len(target):
        raise ValueError(f"Two target columns map to the same edge attribute: {target}")

    return FieldMap(source=source, target=target)


def load_mapping(path: Path) -> pd.DataFrame:
    df = pd.read_excel(path)
    return df.drop(columns=[c for c in df.columns if str(c).startswith("Unnamed")])


def split_unmapped(df: pd.DataFrame, fields: FieldMap) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (usable rows, skipped rows with a reason column)."""
    no_target = df[fields.target_columns].isna().all(axis=1)
    no_source = df[fields.source_columns].isna().any(axis=1)
    reason = pd.Series(pd.NA, index=df.index, dtype="object")
    reason = reason.mask(no_source, "empty source cell")
    reason = reason.mask(no_target, "no target")
    skipped = df.loc[reason.notna()].assign(reason=reason[reason.notna()])
    return df.loc[reason.isna()], skipped


def build_entries(df: pd.DataFrame, fields: FieldMap) -> tuple[list[dict], list[dict], list[str]]:
    """Convert mapping rows into randonneur `replace` and `disaggregate` entries."""
    source_cols, target_cols = fields.source_columns, fields.target_columns
    # Same source can appear in several databases with identical mappings: deduplicate.
    mapped = df.drop_duplicates(subset=source_cols + target_cols + ["multiplier"])

    replace: list[dict] = []
    disaggregate: list[dict] = []
    warnings: list[str] = []

    for key, group in mapped.groupby(source_cols, sort=True):
        key = key if isinstance(key, tuple) else (key,)
        source = fields.source_dict(key)
        extra: dict = {}
        if "linking_method" in group.columns:
            methods = sorted(group["linking_method"].dropna().unique())
            extra["comment"] = f"Linking method: {', '.join(methods)}"

        # Merge repeated targets within one source (allocations summed)
        allocations = group.groupby(target_cols, sort=False, dropna=False)["multiplier"].sum()
        if len(allocations) < len(group):
            warnings.append(f"Merged duplicate targets (allocations summed): {source}")

        if len(allocations) == 1:
            target_values, factor = next(iter(allocations.items()))
            target_values = target_values if isinstance(target_values, tuple) else (target_values,)
            entry = {"source": source, "target": fields.target_dict(target_values)}
            if abs(factor - 1) > 1e-12:
                entry["conversion_factor"] = float(factor)
            replace.append(entry | extra)
        else:
            targets = [
                fields.target_dict(values if isinstance(values, tuple) else (values,))
                | {"allocation": float(allocation)}
                for values, allocation in allocations.items()
            ]
            disaggregate.append({"source": source, "targets": targets} | extra)

    return replace, disaggregate, warnings


def build_datapackage_tech(
    input_path: Path,
    source_columns: list[str] | None = None,
    source_renames: dict[str, str] | None = None,
    target_renames: dict[str, str] | None = None,
    name: str = DEFAULT_NAME,
    target_id: str = "ecoinvent-3.11-cutoff",
    source_id: str = "simapro-agrifood-unregionalized",
    version: str = "1.0.0",
    contributors: list[dict] | None = None,
    licenses: list[dict] | None = None,
) -> tuple[rn.Datapackage, pd.DataFrame, list[str]]:
    """Return (datapackage, skipped rows, warnings) without writing anything.

    source_columns: "FROM_" columns to match on; each matches the edge attribute named like
                    the column without "FROM_". Default ["FROM_SimaPro_name", "FROM_SimaPro_unit"].
                    Column names are found in the Excel file case-insensitively.
    source_renames: optional {"FROM_<column>": "<edge attribute>"} to match a source column
                    against a differently named edge attribute.
    target_renames: optional {"TO_<column>": "<edge attribute>"} for target columns that
                    should not simply lose their "TO_" prefix.
    """
    df = load_mapping(input_path)
    fields = build_field_map(df, source_columns, source_renames, target_renames)
    usable, skipped = split_unmapped(df, fields)
    replace, disaggregate, warnings = build_entries(usable, fields)

    databases = sorted(df["database"].unique()) if "database" in df.columns else []
    dp = rn.Datapackage(
        name=name,
        description=(
            "Technosphere migration from SimaPro exports"
            + (f" of {'; '.join(databases)}" if databases else "")
            + f" to {target_id}. Source matched on "
            + ", ".join(f"{a} ({c})" for c, a in fields.source.items())
            + "; target carries all TO_ columns of the mapping file."
        ),
        contributors=contributors or DEFAULT_CONTRIBUTORS,
        mapping_source=fields.mapping_labels("source"),
        mapping_target=fields.mapping_labels("target"),
        source_id=source_id,
        target_id=target_id,
        created=datetime.now(timezone.utc),
        version=version,
        licenses=licenses or [LICENSES["CC-BY-4.0"]],
        graph_context=["edges"],
    )
    if replace:
        dp.add_data("replace", replace)
    if disaggregate:
        dp.add_data("disaggregate", disaggregate)

    return dp, warnings


def write_outputs_tech(dp: rn.Datapackage, output_dir: Path) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    out = dp.to_json(output_dir / f"{dp.name}.json")
    return out



if __name__ == "__main__":
    here = Path(__file__).parent

    dp, warnings = build_datapackage_tech(
        here / "technosphere_mapping_AGB.xlsx",
        source_columns=["FROM_SimaPro_name", "FROM_unit"],
        target_id="ecoinvent-3.11-cutoff",
        contributors=None,
    )
    write_outputs_tech(dp, here / "output")
