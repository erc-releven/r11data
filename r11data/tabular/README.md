# Releven Spreadsheet Conversion

The module contains triple generation logic for converting Releven spreadsheet data to STAR Graph RDF.

## URI Minting

URIs are deterministic and follow the RELEVEN URI policy (`RELEVEN/uri_policy.md` in the PBWgraph repository), so that entities and assertions found in several spreadsheets, or also in the PBW import, get the same URI.

`mkuri` NFC-normalises, strips and lowercases its arguments, joins them with ` / ` and uses the first 36 characters of the SHA256 hex digest. `None` arguments are left out. Calling it without arguments still yields a random UUID4 URI; the generators run by the CLI don't do this.

The main recipes, some of them defined on the base class in `triple_generators/bases.py`, are:

| Entity | Hash components |
| --- | --- |
| Assertion (`star:E13_*`) | property key / subject / object / authority / passage |
| `spec:Publication` | class / edition / `https://r11.eu/` |
| Passage (`crm:E33_Linguistic_Object`) | publication / reference / excerpt |
| `spec:Author_Group` | class / sorted member names joined with `; ` / `https://r11.eu/` |
| `crm:E74_Group` | class / identifier / `https://r11.eu/` |
| Vocabulary term (`sdhss:C2`, `C12`, `C24`, `C29`, `spec:Place_Type`, `crm:E55_Type`, `crm:E57_Material` etc.) | class / label |
| Embodiment (`sdhss:C1`, `C13`, `C23`, `C21`) | class / person / vocabulary term / passage, or authority if there is no passage |
| `crm:E52_Time-Span` | class / date or dates |
| `crm:E53_Place` | class / WKT point |

Each assertion of a role, religion, language or ethnicity has its own embodiment, because sources can disagree about when it applied.

The WKT point is only used for the hash, and must match the stardata app: `POINT(longitude latitude)`, with numbers in their shortest form (`20`, not `20.0`). For Pleiades it is the representative point, even if the place has a line or an area. `crm:P168_place_is_defined_by` holds JSON, always with a `coordinates` key, e.g. `{"coordinates":{"latitude":43.5,"longitude":0.0}}`, and keeps the full line or area.


## Command Line Interface

The module features a simple CLI for running the triple generators and serializing RDF to files on disc.

```shell
uv run python cli.py --help
```

The above command displays a help page including all currently defined triple generators.

To run all defined triple generators, simply execute the CLI without arguments, optionally with an `--output` option:

```shell
uv run python cli.py --output somewhere/
```

The default output location is `output/` relativ to the shell the script is run in.

To run only a selection of triple generators, pass the triple generator names as arguments:

```shell
uv run python cli.py persons places social_relationships
```
