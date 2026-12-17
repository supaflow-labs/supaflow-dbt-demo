"""Run the synthetic demo against local Parquet in a fresh directory."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

import duckdb
import yaml

ROOT = Path(__file__).resolve().parents[1]


def local_type(name):
    if name.startswith("NUMBER("):
        return name.replace("NUMBER", "DECIMAL")
    return {"TIMESTAMP_NTZ(9)": "TIMESTAMP_NS", "TIMESTAMP_TZ(9)": "TIMESTAMPTZ"}.get(name, name)


def prepare(work):
    contract = json.loads((ROOT / "metadata/source_contract.json").read_text())
    database = work / "SUPA_DB.duckdb"
    with duckdb.connect(str(database)) as con:
        for table in contract["tables"]:
            seed = table["seed"]
            csv = ROOT / "seeds" / table["source"] / f"{seed}.csv"
            parquet = work / f"{seed}.parquet"
            types = {c["name"]: local_type(c["snowflake_type"]) for c in table["columns"]}
            con.read_csv(str(csv), header=True, dtype=types).write_parquet(str(parquet))
            schema = "SUPAFLOW_DEMO_" + table["schema_suffix"]
            con.execute(f'create schema if not exists "{schema}"')
            con.execute(f"set schema = '{schema}'")
            con.read_parquet(str(parquet)).create_view(table["table"])
    target = dict(type="duckdb", path=str(database), schema="SUPAFLOW_DEMO", threads=2,
                  settings={"TimeZone": "UTC"})
    profile = {"supaflow_customer_demo": {"target": "local", "outputs": {"local": target}}}
    (work / "profiles.yml").write_text(yaml.safe_dump(profile))


def export_business_models(work):
    # Export only the business layer. Keep raw inputs and test expectations separate.
    with duckdb.connect(str(work / "business.duckdb")) as con:
        path = str(work / "SUPA_DB.duckdb").replace("'", "''")
        con.execute(f"attach '{path}' as SUPA_DB (read_only)")
        for schema, models in (
            ("SUPAFLOW_DEMO_INTERMEDIATE", ("int_sales_pipeline_summary", "int_customer_engagement",
                                            "int_customer_financial_health", "int_customer_purchased_products")),
            ("SUPAFLOW_DEMO", ("customer_360", "expansion_audience", "excluded_customers", "receivables_aging")),
        ):
            for name in models:
                con.execute(f'create table "{name}" as select * from SUPA_DB."{schema}"."{name}"')


def main(work):
    work.mkdir(parents=True, exist_ok=False)
    prepare(work)
    dbt = Path(sys.executable).with_name("dbt")
    for _ in range(2):
        subprocess.run([dbt, "build", "--select", "resource_type:model",
                        "resource_type:test", "resource_type:snapshot", "--profiles-dir", work,
                        "--target-path", work / "target", "--log-path", work / "logs"],
                       cwd=ROOT, check=True, env={**os.environ, "DBT_SEND_ANONYMOUS_USAGE_STATS": "false"})

    export_business_models(work)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="New local output directory")
    main(parser.parse_args().directory.resolve())
