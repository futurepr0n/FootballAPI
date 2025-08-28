-- Drop existing objects to ensure a clean slate
DROP VIEW IF EXISTS player_passing_stats CASCADE;
DROP VIEW IF EXISTS player_rushing_stats CASCADE;
DROP VIEW IF EXISTS player_receiving_stats CASCADE;
DROP TABLE IF EXISTS team_game_stats CASCADE;
DROP TABLE IF EXISTS player_game_stats CASCADE;
DROP TABLE IF EXISTS games CASCADE;
DROP TABLE IF EXISTS players CASCADE;
DROP TABLE IF EXISTS teams CASCADE;
DROP FUNCTION IF EXISTS update_updated_at_column() CASCADE;

-- FootballTracker Database Schema
-- PostgreSQL Database Schema for NFL Analytics Platform
-- Created: 2025-08-26

-- Create database (run this separately as superuser)
-- CREATE DATABASE football_tracker;
-- CREATE USER football_user WITH PASSWORD 'football_pass';
-- GRANT ALL PRIVILEGES ON DATABASE football_tracker TO football_user;

-- Connect to football_tracker database before running below

-- Teams table - NFL team information
CREATE TABLE teams (
    id SERIAL PRIMARY KEY,
    abbreviation VARCHAR(3) UNIQUE NOT NULL,
    name VARCHAR(100) NOT NULL,
    city VARCHAR(50),
    conference VARCHAR(3) CHECK (conference IN ('AFC', 'NFC')),
    division VARCHAR(10),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Players table - NFL player roster information
CREATE TABLE players (
    id SERIAL PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    player_id VARCHAR(50) UNIQUE,
    team_id INTEGER REFERENCES teams(id),
    position VARCHAR(10),
    jersey_number INTEGER,
    age INTEGER,
    height VARCHAR(10),
    weight INTEGER,
    active BOOLEAN DEFAULT true,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Games table - NFL game information
CREATE TABLE games (
    id SERIAL PRIMARY KEY,
    game_id VARCHAR(20) UNIQUE NOT NULL,
    date DATE NOT NULL,
    week INTEGER,
    season INTEGER NOT NULL,
    season_type VARCHAR(20) CHECK (season_type IN ('preseason', 'regular', 'playoffs')),
    home_team_id INTEGER REFERENCES teams(id),
    away_team_id INTEGER REFERENCES teams(id),
    home_score INTEGER DEFAULT 0,
    away_score INTEGER DEFAULT 0,
    status VARCHAR(20) DEFAULT 'scheduled',
    completed BOOLEAN DEFAULT false,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Player Game Statistics table - Individual player performance by game
CREATE TABLE player_game_stats (
    id SERIAL PRIMARY KEY,
    player_id INTEGER REFERENCES players(id) ON DELETE CASCADE,
    game_id INTEGER REFERENCES games(id) ON DELETE CASCADE,
    team_id INTEGER REFERENCES teams(id),
    
    -- Passing statistics
    passing_attempts INTEGER DEFAULT 0,
    passing_completions INTEGER DEFAULT 0,
    passing_yards INTEGER DEFAULT 0,
    passing_touchdowns INTEGER DEFAULT 0,
    interceptions INTEGER DEFAULT 0,
    qb_rating DECIMAL(5,2),
    longest_pass INTEGER DEFAULT 0,
    
    -- Rushing statistics
    rushing_attempts INTEGER DEFAULT 0,
    rushing_yards INTEGER DEFAULT 0,
    rushing_touchdowns INTEGER DEFAULT 0,
    rushing_avg DECIMAL(4,2),
    longest_rush INTEGER DEFAULT 0,
    
    -- Receiving statistics
    receptions INTEGER DEFAULT 0,
    receiving_yards INTEGER DEFAULT 0,
    receiving_touchdowns INTEGER DEFAULT 0,
    targets INTEGER DEFAULT 0,
    receiving_avg DECIMAL(4,2),
    longest_reception INTEGER DEFAULT 0,
    
    -- Kicking statistics
    field_goals_made INTEGER DEFAULT 0,
    field_goals_attempted INTEGER DEFAULT 0,
    field_goal_percentage DECIMAL(5,2),
    extra_points_made INTEGER DEFAULT 0,
    extra_points_attempted INTEGER DEFAULT 0,
    longest_field_goal INTEGER DEFAULT 0,
    kicking_points INTEGER DEFAULT 0,
    
    -- Punting statistics
    punts INTEGER DEFAULT 0,
    punt_yards INTEGER DEFAULT 0,
    punt_avg DECIMAL(4,2),
    longest_punt INTEGER DEFAULT 0,
    punts_inside_20 INTEGER DEFAULT 0,
    
    -- Defensive statistics
    tackles INTEGER DEFAULT 0,
    assists INTEGER DEFAULT 0,
    sacks DECIMAL(3,1) DEFAULT 0,
    fumbles_recovered INTEGER DEFAULT 0,
    fumbles_forced INTEGER DEFAULT 0,
    interceptions_defense INTEGER DEFAULT 0,
    passes_defended INTEGER DEFAULT 0,
    
    -- Additional metadata
    snap_count INTEGER DEFAULT 0,
    snap_percentage DECIMAL(5,2),
    target_share DECIMAL(5,2),
    
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    
    -- Ensure unique combination of player and game
    UNIQUE(player_id, game_id)
);

-- Team Game Statistics table - Team performance by game
CREATE TABLE team_game_stats (
    id SERIAL PRIMARY KEY,
    team_id INTEGER REFERENCES teams(id) ON DELETE CASCADE,
    game_id INTEGER REFERENCES games(id) ON DELETE CASCADE,
    
    -- Offensive statistics
    points_scored INTEGER DEFAULT 0,
    total_yards INTEGER DEFAULT 0,
    passing_yards INTEGER DEFAULT 0,
    rushing_yards INTEGER DEFAULT 0,
    first_downs INTEGER DEFAULT 0,
    third_down_attempts INTEGER DEFAULT 0,
    third_down_conversions INTEGER DEFAULT 0,
    red_zone_attempts INTEGER DEFAULT 0,
    red_zone_scores INTEGER DEFAULT 0,
    
    -- Defensive statistics  
    points_allowed INTEGER DEFAULT 0,
    yards_allowed INTEGER DEFAULT 0,
    turnovers_forced INTEGER DEFAULT 0,
    sacks_team DECIMAL(3,1) DEFAULT 0,
    
    -- Special teams
    field_goals_made_team INTEGER DEFAULT 0,
    field_goals_attempted_team INTEGER DEFAULT 0,
    
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    
    -- Ensure unique combination of team and game
    UNIQUE(team_id, game_id)
);

-- Indexes for performance optimization
-- Player game stats indexes
CREATE INDEX idx_player_game_stats_player_id ON player_game_stats(player_id);
CREATE INDEX idx_player_game_stats_game_id ON player_game_stats(game_id);
CREATE INDEX idx_player_game_stats_team_id ON player_game_stats(team_id);
CREATE INDEX idx_player_game_stats_passing_yards ON player_game_stats(passing_yards DESC);
CREATE INDEX idx_player_game_stats_rushing_yards ON player_game_stats(rushing_yards DESC);
CREATE INDEX idx_player_game_stats_receiving_yards ON player_game_stats(receiving_yards DESC);

-- Games indexes
CREATE INDEX idx_games_season_week ON games(season, week);
CREATE INDEX idx_games_season_type ON games(season_type);
CREATE INDEX idx_games_date ON games(date);
CREATE INDEX idx_games_status ON games(status);

-- Players indexes
CREATE INDEX idx_players_position ON players(position);
CREATE INDEX idx_players_team_id ON players(team_id);
CREATE INDEX idx_players_active ON players(active);

-- Teams indexes
CREATE INDEX idx_teams_conference ON teams(conference);
CREATE INDEX idx_teams_division ON teams(division);

-- Team game stats indexes
CREATE INDEX idx_team_game_stats_team_id ON team_game_stats(team_id);
CREATE INDEX idx_team_game_stats_game_id ON team_game_stats(game_id);

-- Create views for common queries
-- Cumulative passing stats view
CREATE VIEW player_passing_stats AS
SELECT 
    p.id as player_id,
    p.name,
    p.position,
    t.abbreviation as team,
    t.name as team_name,
    COUNT(pgs.game_id) as games_played,
    SUM(pgs.passing_attempts) as passing_attempts,
    SUM(pgs.passing_completions) as passing_completions,
    SUM(pgs.passing_yards) as passing_yards,
    SUM(pgs.passing_touchdowns) as passing_touchdowns,
    SUM(pgs.interceptions) as interceptions,
    CASE 
        WHEN SUM(pgs.passing_attempts) > 0 
        THEN ROUND((SUM(pgs.passing_completions)::decimal / SUM(pgs.passing_attempts)) * 100, 1)
        ELSE 0 
    END as completion_percentage,
    CASE 
        WHEN SUM(pgs.passing_attempts) > 0 
        THEN ROUND(SUM(pgs.passing_yards)::decimal / SUM(pgs.passing_attempts), 2)
        ELSE 0 
    END as yards_per_attempt,
    AVG(pgs.qb_rating) as avg_qb_rating,
    MAX(pgs.longest_pass) as longest_pass
FROM players p
JOIN teams t ON p.team_id = t.id
LEFT JOIN player_game_stats pgs ON p.id = pgs.player_id
WHERE p.position = 'QB' AND p.active = true
GROUP BY p.id, p.name, p.position, t.abbreviation, t.name
HAVING SUM(pgs.passing_attempts) > 0
ORDER BY SUM(pgs.passing_yards) DESC;

-- Cumulative rushing stats view
CREATE VIEW player_rushing_stats AS
SELECT 
    p.id as player_id,
    p.name,
    p.position,
    t.abbreviation as team,
    t.name as team_name,
    COUNT(pgs.game_id) as games_played,
    SUM(pgs.rushing_attempts) as rushing_attempts,
    SUM(pgs.rushing_yards) as rushing_yards,
    SUM(pgs.rushing_touchdowns) as rushing_touchdowns,
    CASE 
        WHEN SUM(pgs.rushing_attempts) > 0 
        THEN ROUND(SUM(pgs.rushing_yards)::decimal / SUM(pgs.rushing_attempts), 2)
        ELSE 0 
    END as yards_per_carry,
    MAX(pgs.longest_rush) as longest_rush
FROM players p
JOIN teams t ON p.team_id = t.id
LEFT JOIN player_game_stats pgs ON p.id = pgs.player_id
WHERE p.active = true
GROUP BY p.id, p.name, p.position, t.abbreviation, t.name
HAVING SUM(pgs.rushing_attempts) > 0
ORDER BY SUM(pgs.rushing_yards) DESC;

-- Cumulative receiving stats view
CREATE VIEW player_receiving_stats AS
SELECT 
    p.id as player_id,
    p.name,
    p.position,
    t.abbreviation as team,
    t.name as team_name,
    COUNT(pgs.game_id) as games_played,
    SUM(pgs.targets) as targets,
    SUM(pgs.receptions) as receptions,
    SUM(pgs.receiving_yards) as receiving_yards,
    SUM(pgs.receiving_touchdowns) as receiving_touchdowns,
    CASE 
        WHEN SUM(pgs.targets) > 0 
        THEN ROUND((SUM(pgs.receptions)::decimal / SUM(pgs.targets)) * 100, 1)
        ELSE 0 
    END as catch_percentage,
    CASE 
        WHEN SUM(pgs.receptions) > 0 
        THEN ROUND(SUM(pgs.receiving_yards)::decimal / SUM(pgs.receptions), 2)
        ELSE 0 
    END as yards_per_reception,
    MAX(pgs.longest_reception) as longest_reception
FROM players p
JOIN teams t ON p.team_id = t.id
LEFT JOIN player_game_stats pgs ON p.id = pgs.player_id
WHERE p.position IN ('WR', 'TE', 'RB') AND p.active = true
GROUP BY p.id, p.name, p.position, t.abbreviation, t.name
HAVING SUM(pgs.receptions) > 0
ORDER BY SUM(pgs.receiving_yards) DESC;

-- Grant permissions to football_user
GRANT ALL ON ALL TABLES IN SCHEMA public TO football_user;
GRANT ALL ON ALL SEQUENCES IN SCHEMA public TO football_user;

-- Insert default NFL teams data
INSERT INTO teams (abbreviation, name, city, conference, division) VALUES
-- AFC East
('BUF', 'Bills', 'Buffalo', 'AFC', 'East'),
('MIA', 'Dolphins', 'Miami', 'AFC', 'East'),
('NE', 'Patriots', 'New England', 'AFC', 'East'),
('NYJ', 'Jets', 'New York', 'AFC', 'East'),

-- AFC North
('BAL', 'Ravens', 'Baltimore', 'AFC', 'North'),
('CIN', 'Bengals', 'Cincinnati', 'AFC', 'North'),
('CLE', 'Browns', 'Cleveland', 'AFC', 'North'),
('PIT', 'Steelers', 'Pittsburgh', 'AFC', 'North'),

-- AFC South
('HOU', 'Texans', 'Houston', 'AFC', 'South'),
('IND', 'Colts', 'Indianapolis', 'AFC', 'South'),
('JAX', 'Jaguars', 'Jacksonville', 'AFC', 'South'),
('TEN', 'Titans', 'Tennessee', 'AFC', 'South'),

-- AFC West
('DEN', 'Broncos', 'Denver', 'AFC', 'West'),
('KC', 'Chiefs', 'Kansas City', 'AFC', 'West'),
('LV', 'Raiders', 'Las Vegas', 'AFC', 'West'),
('LAC', 'Chargers', 'Los Angeles', 'AFC', 'West'),

-- NFC East
('DAL', 'Cowboys', 'Dallas', 'NFC', 'East'),
('NYG', 'Giants', 'New York', 'NFC', 'East'),
('PHI', 'Eagles', 'Philadelphia', 'NFC', 'East'),
('WSH', 'Commanders', 'Washington', 'NFC', 'East'),

-- NFC North
('CHI', 'Bears', 'Chicago', 'NFC', 'North'),
('DET', 'Lions', 'Detroit', 'NFC', 'North'),
('GB', 'Packers', 'Green Bay', 'NFC', 'North'),
('MIN', 'Vikings', 'Minnesota', 'NFC', 'North'),

-- NFC South
('ATL', 'Falcons', 'Atlanta', 'NFC', 'South'),
('CAR', 'Panthers', 'Carolina', 'NFC', 'South'),
('NO', 'Saints', 'New Orleans', 'NFC', 'South'),
('TB', 'Buccaneers', 'Tampa Bay', 'NFC', 'South'),

-- NFC West
('ARI', 'Cardinals', 'Arizona', 'NFC', 'West'),
('LAR', 'Rams', 'Los Angeles', 'NFC', 'West'),
('SEA', 'Seahawks', 'Seattle', 'NFC', 'West'),
('SF', '49ers', 'San Francisco', 'NFC', 'West');

-- Create a function to update updated_at timestamp
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ LANGUAGE 'plpgsql';

-- Create triggers to automatically update updated_at
CREATE TRIGGER update_teams_updated_at BEFORE UPDATE ON teams
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_players_updated_at BEFORE UPDATE ON players
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_games_updated_at BEFORE UPDATE ON games
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_player_game_stats_updated_at BEFORE UPDATE ON player_game_stats
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_team_game_stats_updated_at BEFORE UPDATE ON team_game_stats
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();