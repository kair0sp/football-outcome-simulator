# Project Log

Please regularly update this file to record your project progress. You should be updating the project log _at least_ once a fortnight.

## Semester 1

- Conducted research for my final solution including: datasources, machine learning techniques, statistical methods and colour schemes that I will use for the front-end.
- Set-up Django virtual environment in which I will be doing my programming in. I created all the html, js files and some python files that I will use.
- Designed and fully normalised the database that I will later implement into my system.



## Semester 2

## Weeks 1-2 (12/1 - 25/1)

- Set-up MySQL server.
- Implemented previously designed database by creating models in Django, ensuring that I have linked it properly to the MySQL server that I have created.


## Weeks 3-4 (26/1 - 8/2)

- Scraped the data needed for my machine learning using Python. The data that I scraped was fixtures and scorelines from every Premier League fixture from the 1993/94 season to the 2024/25 season.
- Inputted this scraped and cleaned data into the database that I have created prior, ensuring that the data is in its respective table.


## Weeks 5-6 (9/2 - 22/2)

- Implemented navbar.
- Designed basic skeleton for UI which will later be built upon and polished.
- Fixed url routing bugs when clicking links.


## Weeks 7-8 (23/2 - 8/3)

- Added hero, body and footer sections to home page. These will later be refined.
- Removed the first 2 seasons from my database as they were 42 games long compared to the conventional 38 EPL games.
- Implemented data services to convert database data into python dataframes.
- Completed feature engineering. My Model will use these features during training.


## Weeks 9-10 (9/3 - 22/3)

- Implemented dynamic statistical model which will be used as part of the prediction model.
- Produced graphs to analyse and evaluate the validity of this model.
- Began working on the machine learning model which will be used in conjunction with the statistical model to create one robust prediction model.


## Weeks 11-12 (23/3 - 5/4)
- Implemented a correction for the underestimated number of draws in single match simulations.
- Blended my machine learning model and statistical model together to create a combined ensemble model (only used for the match simulator)
- Began developing the scenario simulator logic as well as some of the front end intergration for it.


## Weeks 13-14 (6/4 - 19/4)
- Implemented probability explorer, scenario explorer, match simulation and season simulation pages.


## Weeks 15-16 (20/4 - 27/4)

- Carried out unit, intergration, functional and edge case handling tests
- Polished UI, added badges to teams, changed from a dark navy theme to a light theme
- Implemented how it works page
- Removed account, privacy, faq and contact pages
- Optimised probability scenario simulation through verctorisation