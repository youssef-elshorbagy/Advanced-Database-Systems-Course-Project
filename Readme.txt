Advanced Database Systems - Course Project
Ain Shams University, Faculty of Engineering, Credit Hours Engineering Programs
Presented to: Dr. Wael Mohamed Mohamed Abouelsaadat
Semester: Fall 2026

Team members
------------
1. Youssef Moustafa Elsayed   ID: 22P0047
2. Nour Eldeen Ahmed Rehab    ID: 22P0040
3. Mostafa Fouad Ahmed        ID: 22P0077
4. Ibrahim Shaker             ID: 22P0056

Project
-------
PostgreSQL query plans, indexes and join algorithms. Parts A to E are run on a
small dataset (2,680 matches / 58,960 players) and repeated in Part F on a large
dataset (15,000,000 matches / 150,000,000 players).

Files
-----
Readme.txt                          This file.
AdvDB_Course_Project_Report.pdf     The report: EXPLAIN ANALYZE outputs and the
                                    justification for every question (Parts A to F).
populate.py                         Python program (small window with buttons) that
                                    creates and populates the two tables.
myProject.sql                       Commands used for the small dataset (database cupdb).
myProject_large.sql                 Commands used for the large dataset (database cupdb_big).

Tools used
----------
PostgreSQL 19, pgAdmin 4 (Query Tool), Python 3 with psycopg2.

How to populate the tables (populate.py)
----------------------------------------
1. Install the driver once:   pip install psycopg2-binary
   (if it is missing, the program offers to install it when it starts).
2. Run:                       python populate.py
3. Enter the host, port, user and password of your PostgreSQL server.
4. Press "Populate" on the small or the large card.
   - Small dataset: database cupdb, finishes in seconds.
   - Large dataset: database cupdb_big, needs about 15-20 GB of free disk space
     and took about 93 minutes on our machine.
   The program creates the database and the two tables, loads the rows, adds the
   primary keys, runs ANALYZE and shows the three counts:
       cup_matches = 2,680        / 15,000,000
       played_in   = 58,960       / 150,000,000
       names containing "pele" = 118 / 250,000
   If a database is already populated, the program only shows its counts.

How to run the queries
----------------------
1. Open pgAdmin and connect to cupdb (small) or cupdb_big (large).
2. Open myProject.sql or myProject_large.sql in the Query Tool.
3. The commands are commented out. Remove the "--" in front of one command at a
   time, run it, then comment it again. Each command is labelled with the
   question it answers (for example A.Q1, A.Q3).
4. Every index created during a part is dropped at the end of that part.
5. In Part E the planner switches (SET enable_hashjoin, enable_nestloop,
   enable_mergejoin) are reset at the end with RESET.
