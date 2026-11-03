# Warehouse

BigQuery dataset `data-engineering-i2.ytno_warehouse` (`europe-west1`), built
from bronze.

| File | What it does |
|---|---|
| `l04_build.py` | Loads the working set, builds the tuned tables and `mv_daily_demand`, runs every measurement with the cache off, trips the cap |
| `results/l04_results.json`, `.md` | The raw numbers behind [warehouse tuning](../docs/warehouse-tuning.md) |
| `requirements.txt` | Pinned dependencies |

```bash
pip install -r warehouse/requirements.txt
python warehouse/l04_build.py      # rebuilds and re-measures; ~3 min
```

Every query runs with `maximum_bytes_billed` = 1 GiB
([ADR-0004](../docs/adr/0004-warehouse-pricing.md)).
