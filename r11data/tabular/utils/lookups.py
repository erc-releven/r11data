"""Lookups derived from the contents of a sheet."""

from functools import cache

from r11data.tabular.utils.df_utils import Sheets


@cache
def author_group_titles(sheets: Sheets) -> dict[str, str]:
    """Mapping of author group identifiers to group titles.

    The title consists of the sorted member names, as in the PBW import;
    the identifiers in the sheets don't list members in a consistent order.
    """
    members: dict[str, set[str]] = {}
    df = sheets.author_groups
    for group, member in zip(df["Group identifier"], df["Group member"]):
        members.setdefault(group, set()).add(member.split(" / ", 1)[-1].strip())
    return {group: "; ".join(sorted(names)) for group, names in members.items()}
