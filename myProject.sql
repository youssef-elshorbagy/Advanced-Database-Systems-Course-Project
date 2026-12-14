-- =========== Intiation Steps =========== 
--SELECT version();

/*
CREATE TABLE cup_matches (
    mid          INT PRIMARY KEY,
    round        VARCHAR(20),
    year         INT,
    num_ratings  INT,
    rating       NUMERIC(3,1)
);

CREATE TABLE played_in (
    mid       INT,
    name      VARCHAR(50),
    year      INT,
    position  INT,
    PRIMARY KEY (mid, name)
);
*/

-- populated the tables using populate.py

--SELECT COUNT(*) FROM cup_matches;
--SELECT COUNT(*) FROM played_in;
--SELECT COUNT(*) FROM played_in WHERE name LIKE '%pele%';
--ANALYZE VERBOSE cup_matches;
--ANALYZE VERBOSE played_in;
--SELECT indexname FROM pg_indexes WHERE schemaname='public';

-- =========== Part A =========== 
--EXPLAIN (ANALYZE, BUFFERS, TIMING OFF) SELECT * FROM played_in WHERE position = 1;          -- A.Q1, A.Q2
--CREATE INDEX idx_played_in_position ON played_in(position);
--EXPLAIN (ANALYZE, BUFFERS, TIMING OFF) SELECT * FROM played_in WHERE position = 1;          -- A.Q3, A.Q4
--DROP INDEX idx_played_in_position;

-- =========== Part B =========== 
--EXPLAIN (ANALYZE, BUFFERS, TIMING OFF) SELECT * FROM played_in WHERE name LIKE '%pele%';     -- B.Q1, B.Q2
--CREATE INDEX idx_played_in_name ON played_in(name);
--EXPLAIN (ANALYZE, BUFFERS, TIMING OFF) SELECT * FROM played_in WHERE name LIKE '%pele%';     -- B.Q3, B.Q4
--DROP INDEX idx_played_in_name;

-- =========== Part C ===========
--EXPLAIN (ANALYZE, BUFFERS, TIMING OFF) SELECT * FROM cup_matches WHERE rating*3 > 20;        -- C.Q1, C.Q2
--CREATE INDEX idx_cup_matches_rating ON cup_matches(rating);
--EXPLAIN (ANALYZE, BUFFERS, TIMING OFF) SELECT * FROM cup_matches WHERE rating*3 > 20;        -- C.Q3, C.Q4
--DROP INDEX idx_cup_matches_rating;

-- =========== Part D ===========
--EXPLAIN (ANALYZE, BUFFERS, TIMING OFF) SELECT * FROM cup_matches, played_in WHERE cup_matches.year = played_in.year;                -- D.Q1
--CREATE INDEX idx_cup_matches_year ON cup_matches(year);
--EXPLAIN (ANALYZE, BUFFERS, TIMING OFF) SELECT * FROM cup_matches, played_in WHERE cup_matches.year = played_in.year;                -- D.Q2
--CREATE INDEX idx_played_in_year ON played_in(year);
--EXPLAIN (ANALYZE, BUFFERS, TIMING OFF) SELECT * FROM cup_matches, played_in WHERE cup_matches.year = played_in.year;                -- D.Q4
--DROP INDEX idx_cup_matches_year;
--DROP INDEX idx_played_in_year;

-- =========== Part E ===========
--EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SETTINGS) SELECT * FROM cup_matches, played_in WHERE cup_matches.mid = played_in.mid;                  -- E.Q1
--SET enable_hashjoin = off;
--EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SETTINGS) SELECT * FROM cup_matches, played_in WHERE cup_matches.mid = played_in.mid;                  -- E.Q2
--SET enable_nestloop = off;
--EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SETTINGS) SELECT * FROM cup_matches, played_in WHERE cup_matches.mid = played_in.mid;                  -- E.Q3
--RESET enable_hashjoin;
--RESET enable_nestloop;
--RESET enable_mergejoin;