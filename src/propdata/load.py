"""Load published CSVs into raw.* idempotently.

Price Paid rows carry a record status: A (add), C (change), D (delete). Each file is COPYed into a temp table, then
one MERGE applies it. A row whose content is unchanged is skipped, so loading the same file twice records no change.
Every real change goes to api.change_log (webhooks and the change feed read it).
"""

import csv
import io

import psycopg

PPD_COLS = ["transaction_id", "price", "transfer_date", "postcode", "property_type", "old_new", "tenure", "paon", "saon",
            "street", "locality", "town", "district", "county", "ppd_category", "record_status"]

MERGE_PPD = """
with src as (
  select distinct on (transaction_id)
         trim(both '{}' from transaction_id) as transaction_id, price::int as price, left(transfer_date, 10)::date as transfer_date,
         nullif(postcode, '') as postcode, property_type, old_new = 'Y' as new_build, tenure, nullif(paon, '') as paon,
         nullif(saon, '') as saon, nullif(street, '') as street, nullif(locality, '') as locality, nullif(town, '') as town,
         nullif(district, '') as district, nullif(county, '') as county, ppd_category, record_status
  from tmp_ppd order by transaction_id, record_status desc
), merged as (
  merge into raw.price_paid t using src s on t.transaction_id = s.transaction_id
  when matched and s.record_status = 'D' and not t.is_deleted then
    update set is_deleted = true, loaded_run = %(run)s, updated_at = now()
  when matched and s.record_status <> 'D' and (t.is_deleted or
       (t.price, t.transfer_date, t.postcode, t.property_type, t.new_build, t.tenure, t.paon, t.saon, t.street, t.locality,
        t.town, t.district, t.county, t.ppd_category) is distinct from
       (s.price, s.transfer_date, s.postcode, s.property_type, s.new_build, s.tenure, s.paon, s.saon, s.street, s.locality,
        s.town, s.district, s.county, s.ppd_category)) then
    update set price = s.price, transfer_date = s.transfer_date, postcode = s.postcode, property_type = s.property_type,
      new_build = s.new_build, tenure = s.tenure, paon = s.paon, saon = s.saon, street = s.street, locality = s.locality,
      town = s.town, district = s.district, county = s.county, ppd_category = s.ppd_category, is_deleted = false,
      loaded_run = %(run)s, updated_at = now()
  when not matched and s.record_status <> 'D' then
    insert (transaction_id, price, transfer_date, postcode, property_type, new_build, tenure, paon, saon, street, locality,
            town, district, county, ppd_category, loaded_run)
    values (s.transaction_id, s.price, s.transfer_date, s.postcode, s.property_type, s.new_build, s.tenure, s.paon, s.saon,
            s.street, s.locality, s.town, s.district, s.county, s.ppd_category, %(run)s)
  returning merge_action() as action, t.transaction_id, t.district, t.is_deleted
)
insert into api.change_log (run_id, transaction_id, op, district)
select %(run)s, transaction_id, case when action = 'INSERT' then 'created' when is_deleted then 'deleted' else 'updated' end, district
from merged
returning op
"""


def _copy(conn: psycopg.Connection, table: str, cols: list[str], rows: io.StringIO) -> int:
    n = 0
    with conn.cursor().copy(f"copy {table} ({', '.join(cols)}) from stdin") as cp:
        for row in csv.reader(rows):
            if len(row) != len(cols):
                continue
            cp.write_row(row)
            n += 1
    return n


def load_price_paid(conn: psycopg.Connection, body: bytes, run_id: int) -> dict:
    """Header-less CSV, 16 columns. Returns counts; the caller commits."""
    conn.execute("create temp table tmp_ppd (" + ", ".join(f"{c} text" for c in PPD_COLS) + ") on commit drop")
    rows_in = _copy(conn, "tmp_ppd", PPD_COLS, io.StringIO(body.decode("utf-8-sig")))
    ops = [r[0] for r in conn.execute(MERGE_PPD, {"run": run_id}).fetchall()]
    counts = {"rows_in": rows_in, "inserted": ops.count("created"), "updated": ops.count("updated"), "deleted": ops.count("deleted")}
    counts["unchanged"] = rows_in - len(ops)
    return counts


HPI_MAP = {"Date": "month", "RegionName": "region_name", "AreaCode": "area_code", "AveragePrice": "average_price",
           "Index": "hpi_index", "12m%Change": "change_12m_pct", "SalesVolume": "sales_volume", "DetachedPrice": "detached_price",
           "SemiDetachedPrice": "semi_detached_price", "TerracedPrice": "terraced_price", "FlatPrice": "flat_price"}


def load_hpi(conn: psycopg.Connection, body: bytes, run_id: int) -> dict:
    reader = csv.DictReader(io.StringIO(body.decode("utf-8-sig")))
    cols = list(HPI_MAP.values())
    conn.execute("create temp table tmp_hpi (" + ", ".join(f"{c} text" for c in cols) + ") on commit drop")
    n = 0
    with conn.cursor().copy(f"copy tmp_hpi ({', '.join(cols)}) from stdin") as cp:
        for row in reader:
            cp.write_row([row.get(k) or None for k in HPI_MAP])
            n += 1
    res = conn.execute("""
      insert into raw.hpi (month, region_name, area_code, average_price, hpi_index, change_12m_pct, sales_volume,
                           detached_price, semi_detached_price, terraced_price, flat_price, loaded_run)
      select to_date(month, 'DD/MM/YYYY'), region_name, area_code, average_price::numeric, hpi_index::numeric,
             change_12m_pct::numeric, sales_volume::numeric::int, detached_price::numeric, semi_detached_price::numeric,
             terraced_price::numeric, flat_price::numeric, %(run)s
      from tmp_hpi
      on conflict (area_code, month) do update set average_price = excluded.average_price, hpi_index = excluded.hpi_index,
        change_12m_pct = excluded.change_12m_pct, sales_volume = excluded.sales_volume, loaded_run = excluded.loaded_run
        where (raw.hpi.average_price, raw.hpi.hpi_index, raw.hpi.sales_volume)
              is distinct from (excluded.average_price, excluded.hpi_index, excluded.sales_volume)
      returning (xmax = 0) as inserted""", {"run": run_id}).fetchall()
    ins = sum(1 for r in res if r[0])
    return {"rows_in": n, "inserted": ins, "updated": len(res) - ins, "deleted": 0, "unchanged": n - len(res)}
