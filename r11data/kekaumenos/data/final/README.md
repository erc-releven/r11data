# Final Kekaumenos match data

These files are final. Scripts may read them but must never write to this directory.

| File | Contents |
|---|---|
| `matches_selected_items.json` | The 80 hand-selected matches; input for `generate_triples.py` |
| `matches.csv`, `matches.html` | All 238 candidate matches the selection was made from |
| `kekaumenos_grc.json`, `kekaumenos_eng.json` | The SAWS Greek and English texts as extracted in October 2024 |

`runner.py` writes `matches.csv` and `matches.html` to the directory it is run
from, so any copies outside this directory are working files.

The `r11_uri` values are those of the `RELEVEN_2025` GraphDB repository at the
time of matching and no longer resolve. `generate_triples.py` ignores them and
derives the current passage URIs from the edition, reference and Greek text.

To check that nothing has changed, run this from this directory:

```shell
shasum -a 256 -c SHA256SUMS
```
