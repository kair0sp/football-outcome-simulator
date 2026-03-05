from django.db import models


# table that stores seasons
class Season(models.Model):
    season_id = models.AutoField(primary_key=True)
    season_name = models.CharField(max_length=20, unique=True)
    start_year = models.IntegerField()
    end_year = models.IntegerField()

    def __str__(self):
        return self.season_name


# table that stores every team
class Team(models.Model):
    team_id = models.AutoField(primary_key=True)
    team_name = models.CharField(max_length=100, unique=True)

    def __str__(self):
        return self.team_name


# table that stores every match and its respective score
class Match(models.Model):
    match_id = models.AutoField(primary_key=True)
    match_date = models.DateField(null=True, blank=True)
    season = models.ForeignKey(Season, on_delete=models.CASCADE)

    home_team = models.ForeignKey(Team, related_name='home_team', on_delete=models.CASCADE)
    away_team = models.ForeignKey(Team, related_name='away_team', on_delete=models.CASCADE)

    match_number = models.IntegerField()
    matchweek = models.IntegerField(null=True, blank=True)

    home_goals = models.IntegerField(null=True, blank=True)
    away_goals = models.IntegerField(null=True, blank=True)

    def __str__(self):
        return f"{self.season.season_name}: {self.home_team} vs {self.away_team} (GW{self.matchweek})"