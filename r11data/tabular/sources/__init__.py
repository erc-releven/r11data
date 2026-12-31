import json
from pathlib import Path

BASE = Path(__file__).parent if "__file__" in globals() else Path.cwd()


with (
    open(BASE / "pleiades.json") as pleiades,
    open(BASE / "geonames.json") as geonames,
    open(BASE / "wikidata.json") as wikidata,
):
    # Places that could not be fetched are saved as null.
    _pleiades = {k: json.loads(v) for k, v in json.load(pleiades).items() if v}
    geonames_json = json.load(geonames)
    wikidata_json = {
        k: v
        for k, v in json.load(wikidata).items()
        if v and json.loads(v).get("coordinates") is not None
    }


def _serialize(coordinates) -> str:
    return json.dumps({"coordinates": coordinates}, separators=(",", ":"))


# Pleiades places are identified by their representative point, as in stardata.
pleiades_points = {
    k: _serialize(v["representative_point"])
    for k, v in _pleiades.items()
    if v.get("representative_point") is not None
}
# Lines and areas are kept as such; otherwise the representative point is used.
pleiades_json = {
    k: _serialize(_pleiades[k]["coordinates"])
    if isinstance(_pleiades[k]["coordinates"], list)
    else point
    for k, point in pleiades_points.items()
}
