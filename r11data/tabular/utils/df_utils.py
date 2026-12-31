import re
from functools import cached_property
from typing import Any

import pandas as pd
from r11data.utils.text import nfc
from rdflib import URIRef


def load_df(
    io,
    sheet_name: Any = 0,
    required_columns: list[str] | None = None,
    exclude_columns: list[str] | None = None,
):
    def _filter_columns(df: pd.DataFrame) -> pd.DataFrame:
        req = [] if required_columns is None else required_columns
        excl = [] if exclude_columns is None else exclude_columns

        # keep rows where required columns have values
        for column in req:
            mask = df[column].notna() & df[column].astype(str).str.strip().ne("")
            df = df[mask]

        # keep rows where forbidden columns are empty
        for column in excl:
            mask = df[column].isna() | df[column].astype(str).str.strip().eq("")
            df = df[mask]

        return df

    def _clean_whitespace(df: pd.DataFrame) -> pd.DataFrame:
        df_cleaned = df.copy()

        for col in df_cleaned.columns:
            if df_cleaned[col].dtype == "object":
                df_cleaned[col] = df_cleaned[col].apply(
                    lambda x: (
                        re.sub(r"\s+", " ", nfc(x).strip()) or None
                        if pd.notna(x) and x is not None
                        else x
                    )
                )

        return df_cleaned

    df = (
        pd.read_excel(io=io, sheet_name=sheet_name, dtype=str, engine="calamine")
        .pipe(lambda df: df.where(pd.notna(df), None))  # cast NaN to None
        .pipe(lambda df: df.dropna(how="all"))  # drop all-None rows
        .pipe(_clean_whitespace)  # sanitize whitespace
        .pipe(_filter_columns)  # filter rows with non-truthy required fields
    )

    return df


class Sheets:
    def __init__(self, owner_id: URIRef, io, check: bool = False):
        self.owner_id = owner_id
        self.io = io

        if check:
            self.check_sheets()

    @cached_property
    def persons(self) -> pd.DataFrame:
        return self.load_sheet(
            sheet_name="Persons",
            required_columns=["Identifier"],
            # exclude_columns=["WissKI ID"],
        )

    @cached_property
    def places(self) -> pd.DataFrame:
        return self.load_sheet(sheet_name="Places")

    @cached_property
    def author_groups(self) -> pd.DataFrame:
        return self.load_sheet(sheet_name="Author groups")

    @cached_property
    def actor_groups(self) -> pd.DataFrame:
        return self.load_sheet(sheet_name="Actor groups")

    # the 'Text publications' sheet is really both text expressions and their
    # publications. Disambiguate these into two Sheet properties.
    @cached_property
    def text_publications(self) -> pd.DataFrame:
        return self._load_text_publications(
            required_columns=["Text identifier", "Source text/publication"]
        )

    @cached_property
    def editions(self) -> pd.DataFrame:
        return self._load_text_publications(
            required_columns=["Text identifier", "Edition"]
        )

    def _load_text_publications(self, required_columns: list[str]) -> pd.DataFrame:
        df = self.load_sheet(
            sheet_name="Text publications", required_columns=required_columns
        )
        # Temporary workaround: the text identifier stands in for "Undefined" editions.
        return df.assign(
            Edition=df["Edition"].mask(
                df["Edition"] == "Undefined", df["Text identifier"]
            )
        )

    @cached_property
    def manuscripts(self) -> pd.DataFrame:
        return self.load_sheet(sheet_name="Manuscripts")

    @cached_property
    def social_relationships(self) -> pd.DataFrame:
        return self.load_sheet(sheet_name="Social relationships")

    @cached_property
    def journeys(self) -> pd.DataFrame:
        return self.load_sheet(sheet_name="Journeys")

    @cached_property
    def geopolitical_events(self) -> pd.DataFrame:
        return self.load_sheet(sheet_name="Geopolitical Events")

    @cached_property
    def authority_status(self) -> pd.DataFrame:
        return self.load_sheet(
            sheet_name="Authority Status", required_columns=["Authority ascribed"]
        )

    @cached_property
    def correspondence(self) -> pd.DataFrame:
        return self.load_sheet(sheet_name="Correspondence")

    @cached_property
    def birth_death(self) -> pd.DataFrame:
        return self.load_sheet(sheet_name="Births and deaths")

    @cached_property
    def boulloteria(self) -> pd.DataFrame:
        return self.load_sheet(sheet_name="Boulloteria")

    @cached_property
    def lead_seals(self) -> pd.DataFrame:
        return self.load_sheet(sheet_name="Lead seals")

    @cached_property
    def other_objects(self) -> pd.DataFrame:
        return self.load_sheet(sheet_name="Other objects")

    def load_sheet(
        self,
        sheet_name: str,
        required_columns: list[str] | None = None,
        exclude_columns: list[str] | None = None,
    ) -> pd.DataFrame:
        """Load an Excel file and prepare a sheet for processing."""
        df = load_df(
            io=self.io,
            sheet_name=sheet_name,
            required_columns=required_columns,
            exclude_columns=exclude_columns,
        )

        assert isinstance(df, pd.DataFrame)  # type narrow
        return df

    def check_sheets(self) -> None:
        """Parse an Excel sheet and check if all sheets can be loaded."""
        excel = pd.ExcelFile(self.io, engine="openpyxl")

        for sheet in excel.sheet_names:
            try:
                _ = pd.read_excel(self.io, sheet_name=sheet)
                print(f"ok: {sheet}")
            except Exception as e:
                print(f"exception: {sheet}: {e}")
