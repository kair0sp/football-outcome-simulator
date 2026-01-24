from __future__ import annotations
from pathlib import Path
import re
import pandas as pd
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from main.models import Season, Team, Match


# csv filename format
FILENAME_RE = re.compile(r"^pl_(\d{4})-(\d{2})_scores(?:\.csv)?$", re.IGNORECASE)

# necessary columns from csv
REQUIRED_COLS = ["HomeTeam", "AwayTeam", "FTHG", "FTAG"]


class Command(BaseCommand):
    help = "Import Premier League season CSVs from a folder into the database."

    def add_arguments(self, parser):
        parser.add_argument(
            "--path",
            type=str,
            default="pl_scores",
            help="Folder containing season CSVs (default: pl_scores)",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Parse everything but do not write to the database",
        )
        parser.add_argument(
            "--replace",
            action="store_true",
            help="Delete existing matches for a season before importing (recommended when rerunning).",
        )

    def handle(self, *args, **options):
        data_dir = Path(options["path"])
        dry_run: bool = options["dry_run"]
        replace: bool = options["replace"]

        if not data_dir.exists() or not data_dir.is_dir():
            raise CommandError(f"Folder not found: {data_dir.resolve()}")

        csv_files = sorted(data_dir.glob("*.csv"))
        if not csv_files:
            raise CommandError(f"No CSV files found in: {data_dir.resolve()}")

        total_matches = 0
        total_seasons = 0

        for csv_path in csv_files:
            m = re.search(r"pl_(\d{4})-(\d{2})_scores\.csv$", csv_path.name, re.IGNORECASE)
            if not m:
                self.stdout.write(self.style.WARNING(f"Skipping (bad name): {csv_path.name}"))
                continue

            start_year = int(m.group(1))
            end_two = int(m.group(2))
            end_year = (start_year // 100) * 100 + end_two
            season_name = f"{start_year}/{end_year % 100:02d}"

            # load csv
            try:
                df = pd.read_csv(
                    csv_path,
                    engine="python",
                    encoding="latin1",
                    on_bad_lines="warn",
                    usecols=["HomeTeam", "AwayTeam", "FTHG", "FTAG"],
                )
            except Exception as e:
                raise CommandError(f"Failed to read {csv_path.name}: {e}")
            
            if "Div" in df.columns:
                df = df[df["Div"].astype(str).str.strip().eq("E0")]

            # checking that columns exist in csv
            missing = [c for c in REQUIRED_COLS if c not in df.columns]
            if missing:
                raise CommandError(f"{csv_path.name} missing columns: {missing}")

            # keeping only necessary columns (not match stats, referees etc)
            df = df[REQUIRED_COLS].copy()

            # cleaning fields
            df["HomeTeam"] = df["HomeTeam"].astype(str).str.strip()
            df["AwayTeam"] = df["AwayTeam"].astype(str).str.strip()
            df["FTHG"] = pd.to_numeric(df["FTHG"], errors="coerce").astype("Int64")
            df["FTAG"] = pd.to_numeric(df["FTAG"], errors="coerce").astype("Int64")

            # dropping rows without these fileds
            df = df.dropna(subset=["HomeTeam", "AwayTeam", "FTHG", "FTAG"])

            # sanity check to see if no. seasons is correct
            if len(df) != 380:
                self.stdout.write(
                    self.style.WARNING(
                        f"{csv_path.name}: expected 380 matches but found {len(df)} "
                        f"(continuing anyway)"
                    )
                )

            if dry_run:
                self.stdout.write(f"[DRY RUN] Parsed {csv_path.name} -> {season_name} ({len(df)} matches)")
                total_matches += len(df)
                total_seasons += 1
                continue

            with transaction.atomic():
                # creating a season in the table using given info
                season_obj, created = Season.objects.get_or_create(
                    season_name=season_name,
                    defaults={"start_year": start_year, "end_year": end_year},
                )

                # if season exists already, update start/end years if needed
                updated = False
                if season_obj.start_year != start_year:
                    season_obj.start_year = start_year
                    updated = True
                if season_obj.end_year != end_year:
                    season_obj.end_year = end_year
                    updated = True
                if updated:
                    season_obj.save(update_fields=["start_year", "end_year"])

                # collecting team names
                team_names = set(df["HomeTeam"]).union(set(df["AwayTeam"]))

                existing_names = set(
                    Team.objects.filter(team_name__in=team_names).values_list("team_name", flat=True)
                )
                Team.objects.bulk_create(
                    [Team(team_name=name) for name in (team_names - existing_names)],
                    ignore_conflicts=True,
                )

                teams = {t.team_name: t for t in Team.objects.filter(team_name__in=team_names)}

                # replace matches for a given season if needed
                if replace:
                    Match.objects.filter(season=season_obj).delete()

                # building match rows with given data
                matches = []
                # creating match_number based on csv row order (chronological order)
                for idx, row in enumerate(df.itertuples(index=False), start=1):
                    matches.append(
                        Match(
                            season=season_obj,
                            home_team=teams[row.HomeTeam],
                            away_team=teams[row.AwayTeam],
                            match_number=idx,
                            home_goals=int(row.FTHG),
                            away_goals=int(row.FTAG),
                        )
                    )

                Match.objects.bulk_create(matches, batch_size=2000)

            self.stdout.write(self.style.SUCCESS(f"Imported {season_name}: {len(df)} matches"))
            total_matches += len(df)
            total_seasons += 1

        self.stdout.write(self.style.SUCCESS(f"Done. Seasons processed: {total_seasons}, matches processed: {total_matches}"))