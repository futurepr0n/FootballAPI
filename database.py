#!/usr/bin/env python3
"""
Database connection and management for FootballTracker PostgreSQL backend
Handles connection pooling, query execution, and database operations
"""

import os
import logging
from contextlib import contextmanager
from typing import List, Dict, Any, Optional, Tuple
import psycopg2
from psycopg2 import pool, extras
from psycopg2.extras import RealDictCursor
from datetime import datetime

logger = logging.getLogger(__name__)

class DatabaseManager:
    """PostgreSQL database connection manager with connection pooling"""
    
    def __init__(self):
        self.connection_pool = None
        self.connected = False
        
    def initialize_pool(self, 
                       host: str = 'localhost',
                       port: int = 5432,
                       database: str = 'football_tracker',
                       user: str = 'football_user',
                       password: str = 'football_pass',
                       min_connections: int = 2,
                       max_connections: int = 10):
        """Initialize PostgreSQL connection pool"""
        try:
            self.connection_pool = psycopg2.pool.SimpleConnectionPool(
                min_connections,
                max_connections,
                host=host,
                port=port,
                database=database,
                user=user,
                password=password,
                cursor_factory=RealDictCursor
            )
            self.connected = True
            logger.info(f"Database connection pool initialized: {min_connections}-{max_connections} connections")
            
        except Exception as e:
            logger.error(f"Failed to initialize database connection pool: {str(e)}")
            self.connected = False
            raise
    
    @contextmanager
    def get_connection(self):
        """Context manager for database connections"""
        if not self.connected or not self.connection_pool:
            raise Exception("Database connection pool not initialized")
        
        connection = None
        try:
            connection = self.connection_pool.getconn()
            yield connection
        except Exception as e:
            if connection:
                connection.rollback()
            logger.error(f"Database connection error: {str(e)}")
            raise
        finally:
            if connection:
                self.connection_pool.putconn(connection)
    
    def execute_query(self, query: str, params: Tuple = None) -> List[Dict[str, Any]]:
        """Execute a SELECT query and return results as list of dictionaries"""
        with self.get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(query, params)
                return [dict(row) for row in cursor.fetchall()]
    
    def execute_single(self, query: str, params: Tuple = None) -> Optional[Dict[str, Any]]:
        """Execute a SELECT query and return single result as dictionary"""
        with self.get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(query, params)
                result = cursor.fetchone()
                return dict(result) if result else None
    
    def execute_update(self, query: str, params: Tuple = None) -> int:
        """Execute INSERT/UPDATE/DELETE query and return affected rows count"""
        with self.get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(query, params)
                conn.commit()
                return cursor.rowcount
    
    def execute_batch(self, query: str, params_list: List[Tuple]) -> int:
        """Execute batch INSERT/UPDATE operations"""
        with self.get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.executemany(query, params_list)
                conn.commit()
                return cursor.rowcount

    def execute_insert(self, query: str, params: Tuple = None) -> Optional[int]:
        """Execute an INSERT query and return the id of the new row"""
        with self.get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(query, params)
                result = cursor.fetchone()
                conn.commit()
                return result['id'] if result else None
    
    def get_team_id(self, team_abbreviation: str) -> Optional[int]:
        """Get team ID by abbreviation"""
        query = "SELECT id FROM teams WHERE abbreviation = %s"
        result = self.execute_single(query, (team_abbreviation,))
        return result['id'] if result else None
    
    def get_or_create_player(self, name: str, team_abbreviation: str, 
                           position: str = None, jersey_number: int = None) -> int:
        """Get existing player ID or create new player, return player ID"""
        # First try to find existing player
        query = """
        SELECT p.id FROM players p 
        JOIN teams t ON p.team_id = t.id 
        WHERE p.name = %s AND t.abbreviation = %s
        """
        result = self.execute_single(query, (name, team_abbreviation))
        
        if result:
            return result['id']
        
        # Create new player
        team_id = self.get_team_id(team_abbreviation)
        if not team_id:
            logger.warning(f"Team not found: {team_abbreviation}")
            return None
        
        insert_query = """
        INSERT INTO players (name, team_id, position, jersey_number, active)
        VALUES (%s, %s, %s, %s, %s)
        RETURNING id
        """
        result = self.execute_insert(insert_query, (name, team_id, position, jersey_number, True))
        
        if result:
            logger.info(f"Created new player: {name} ({team_abbreviation})")
            return result
        
        return None
    
    def get_or_create_player_with_espn_id(self, name: str, team_abbreviation: str, 
                                         espn_player_id: str,
                                         position: str = None, jersey_number: int = None) -> int:
        """Get existing player ID by ESPN player ID or create new player, return player ID"""
        # First try to find existing player by ESPN player ID
        query = "SELECT id FROM players WHERE player_id = %s"
        result = self.execute_single(query, (espn_player_id,))
        
        if result:
            return result['id']
        
        # If not found by ESPN ID, try by name and team (for legacy data)
        query = """
        SELECT p.id FROM players p 
        JOIN teams t ON p.team_id = t.id 
        WHERE p.name = %s AND t.abbreviation = %s
        """
        result = self.execute_single(query, (name, team_abbreviation))
        
        if result:
            # Update existing player with ESPN ID
            update_query = "UPDATE players SET player_id = %s WHERE id = %s"
            self.execute_update(update_query, (espn_player_id, result['id']))
            logger.info(f"Updated existing player {name} with ESPN ID: {espn_player_id}")
            return result['id']
        
        # Create new player with ESPN ID
        team_id = self.get_team_id(team_abbreviation)
        if not team_id:
            logger.warning(f"Team not found: {team_abbreviation}")
            return None
        
        insert_query = """
        INSERT INTO players (name, team_id, position, jersey_number, player_id, active)
        VALUES (%s, %s, %s, %s, %s, %s)
        RETURNING id
        """
        result = self.execute_insert(insert_query, (name, team_id, position, jersey_number, espn_player_id, True))
        
        if result:
            logger.info(f"Created new player: {name} ({team_abbreviation}) with ESPN ID: {espn_player_id}")
            return result
        
        return None
    
    def get_or_create_game(self, game_id: str, date: str, week: int, season: int,
                          season_type: str, home_team: str, away_team: str,
                          home_score: int = 0, away_score: int = 0) -> int:
        """Get existing game ID or create new game, return game ID"""
        # First try to find existing game
        query = "SELECT id FROM games WHERE game_id = %s"
        result = self.execute_single(query, (game_id,))
        
        if result:
            return result['id']
        
        # Create new game
        home_team_id = self.get_team_id(home_team)
        away_team_id = self.get_team_id(away_team)
        
        if not home_team_id or not away_team_id:
            logger.warning(f"Teams not found: {home_team} or {away_team}")
            return None
        
        insert_query = """
        INSERT INTO games (game_id, date, week, season, season_type, 
                          home_team_id, away_team_id, home_score, away_score, 
                          status, completed)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING id
        """
        
        status = 'final' if home_score > 0 or away_score > 0 else 'scheduled'
        completed = status == 'final'
        
        result = self.execute_insert(insert_query, (
            game_id, date, week, season, season_type,
            home_team_id, away_team_id, home_score, away_score,
            status, completed
        ))
        
        if result:
            logger.info(f"Created new game: {game_id} - {away_team} @ {home_team}")
            return result
        
        return None
    
    def upsert_player_game_stats(self, player_id: int, game_id: int, team_id: int, stats: Dict[str, Any]) -> bool:
        """Insert or update player game statistics"""
        # Check if record exists
        check_query = "SELECT id FROM player_game_stats WHERE player_id = %s AND game_id = %s"
        existing = self.execute_single(check_query, (player_id, game_id))
        
        if existing:
            # Update existing record
            set_clauses = []
            params = []
            
            for stat_key, stat_value in stats.items():
                set_clauses.append(f"{stat_key} = %s")
                params.append(stat_value)
            
            params.extend([player_id, game_id])
            
            update_query = f"""
            UPDATE player_game_stats 
            SET {', '.join(set_clauses)}, updated_at = CURRENT_TIMESTAMP
            WHERE player_id = %s AND game_id = %s
            """
            
            rows_affected = self.execute_update(update_query, tuple(params))
            return rows_affected > 0
            
        else:
            # Insert new record
            stats['player_id'] = player_id
            stats['game_id'] = game_id
            stats['team_id'] = team_id
            
            columns = list(stats.keys())
            placeholders = ', '.join(['%s'] * len(columns))
            
            insert_query = f"""
            INSERT INTO player_game_stats ({', '.join(columns)})
            VALUES ({placeholders})
            """
            
            rows_affected = self.execute_update(insert_query, tuple(stats.values()))
            return rows_affected > 0
    
    def get_passing_leaders(self, limit: int = 25, season: int = None, 
                           season_type: str = None, team: str = None) -> List[Dict[str, Any]]:
        """Get passing yards leaders with cumulative stats"""
        # Modified to identify QBs by passing stats instead of position field
        conditions = ["p.active = true"]
        params = []
        
        if season:
            conditions.append("g.season = %s")
            params.append(season)
        
        if season_type:
            conditions.append("g.season_type = %s")
            params.append(season_type)
        
        if team:
            conditions.append("t.abbreviation = %s")
            params.append(team)
        
        query = f"""
        SELECT 
            p.name,
            t.abbreviation as team,
            COUNT(DISTINCT g.id) as games_played,
            SUM(pgs.passing_attempts) as attempts,
            SUM(pgs.passing_completions) as completions,
            SUM(pgs.passing_yards) as yards,
            SUM(pgs.passing_touchdowns) as tds,
            SUM(pgs.interceptions) as interceptions,
            CASE 
                WHEN SUM(pgs.passing_attempts) > 0 
                THEN ROUND((SUM(pgs.passing_completions)::decimal / SUM(pgs.passing_attempts)) * 100, 1)
                ELSE 0 
            END as completion_rate,
            AVG(pgs.qb_rating) as rating,
            MAX(pgs.longest_pass) as long
        FROM players p
        JOIN teams t ON p.team_id = t.id
        JOIN player_game_stats pgs ON p.id = pgs.player_id
        JOIN games g ON pgs.game_id = g.id
        WHERE {' AND '.join(conditions)}
        GROUP BY p.id, p.name, t.abbreviation
        HAVING SUM(pgs.passing_yards) > 0
        ORDER BY SUM(pgs.passing_yards) DESC
        LIMIT %s
        """
        
        params.append(limit)
        return self.execute_query(query, tuple(params))
    
    def get_rushing_leaders(self, limit: int = 25, season: int = None,
                           season_type: str = None, team: str = None) -> List[Dict[str, Any]]:
        """Get rushing yards leaders with cumulative stats"""
        conditions = ["p.active = true"]
        params = []
        
        if season:
            conditions.append("g.season = %s")
            params.append(season)
        
        if season_type:
            conditions.append("g.season_type = %s")
            params.append(season_type)
        
        if team:
            conditions.append("t.abbreviation = %s")
            params.append(team)
        
        query = f"""
        SELECT 
            p.name,
            p.position,
            t.abbreviation as team,
            COUNT(DISTINCT g.id) as games_played,
            SUM(pgs.rushing_attempts) as attempts,
            SUM(pgs.rushing_yards) as yards,
            SUM(pgs.rushing_touchdowns) as tds,
            CASE 
                WHEN SUM(pgs.rushing_attempts) > 0 
                THEN ROUND(SUM(pgs.rushing_yards)::decimal / SUM(pgs.rushing_attempts), 2)
                ELSE 0 
            END as avg,
            MAX(pgs.longest_rush) as long
        FROM players p
        JOIN teams t ON p.team_id = t.id
        JOIN player_game_stats pgs ON p.id = pgs.player_id
        JOIN games g ON pgs.game_id = g.id
        WHERE {' AND '.join(conditions)}
        GROUP BY p.id, p.name, p.position, t.abbreviation
        HAVING SUM(pgs.rushing_attempts) > 0
        ORDER BY SUM(pgs.rushing_yards) DESC
        LIMIT %s
        """
        
        params.append(limit)
        return self.execute_query(query, tuple(params))
    
    def get_receiving_leaders(self, limit: int = 25, season: int = None,
                             season_type: str = None, team: str = None) -> List[Dict[str, Any]]:
        """Get receiving yards leaders with cumulative stats"""
        conditions = ["p.active = true"]  # Removed position filter since all players have NULL positions
        params = []
        
        if season:
            conditions.append("g.season = %s")
            params.append(season)
        
        if season_type:
            conditions.append("g.season_type = %s")
            params.append(season_type)
        
        if team:
            conditions.append("t.abbreviation = %s")
            params.append(team)
        
        query = f"""
        SELECT 
            p.name,
            p.position,
            t.abbreviation as team,
            COUNT(DISTINCT g.id) as games_played,
            SUM(pgs.targets) as targets,
            SUM(pgs.receptions) as receptions,
            SUM(pgs.receiving_yards) as yards,
            SUM(pgs.receiving_touchdowns) as tds,
            CASE 
                WHEN SUM(pgs.targets) > 0 
                THEN ROUND((SUM(pgs.receptions)::decimal / SUM(pgs.targets)) * 100, 1)
                ELSE 0 
            END as catch_rate,
            CASE 
                WHEN SUM(pgs.receptions) > 0 
                THEN ROUND(SUM(pgs.receiving_yards)::decimal / SUM(pgs.receptions), 2)
                ELSE 0 
            END as avg,
            MAX(pgs.longest_reception) as long
        FROM players p
        JOIN teams t ON p.team_id = t.id
        JOIN player_game_stats pgs ON p.id = pgs.player_id
        JOIN games g ON pgs.game_id = g.id
        WHERE {' AND '.join(conditions)}
        GROUP BY p.id, p.name, p.position, t.abbreviation
        HAVING SUM(pgs.receiving_yards) > 0
        ORDER BY SUM(pgs.receiving_yards) DESC
        LIMIT %s
        """
        
        params.append(limit)
        return self.execute_query(query, tuple(params))
    
    def get_recent_games(self, limit: int = 50, season: int = None) -> List[Dict[str, Any]]:
        """Get recent games with team information"""
        conditions = []
        params = []
        
        if season:
            conditions.append("g.season = %s")
            params.append(season)
        
        where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        
        query = f"""
        SELECT 
            g.game_id,
            g.date,
            g.week,
            g.season,
            g.season_type,
            ht.abbreviation as home_team,
            at.abbreviation as away_team,
            g.home_score,
            g.away_score,
            g.status,
            g.completed,
            CONCAT(at.abbreviation, ' @ ', ht.abbreviation) as matchup
        FROM games g
        JOIN teams ht ON g.home_team_id = ht.id
        JOIN teams at ON g.away_team_id = at.id
        {where_clause}
        ORDER BY g.date DESC, g.game_id DESC
        LIMIT %s
        """
        
        params.append(limit)
        return self.execute_query(query, tuple(params))
    
    def close_pool(self):
        """Close all connections in the pool"""
        if self.connection_pool:
            self.connection_pool.closeall()
            self.connected = False
            logger.info("Database connection pool closed")

# Global database manager instance
db = DatabaseManager()

def initialize_database(db_config: dict = None):
    """Initialize database connection with a config dictionary, environment variables, or defaults"""
    if not db_config:
        db_config = {
            'host': os.getenv('DB_HOST', 'localhost'),
            'port': int(os.getenv('DB_PORT', 5432)),
            'database': os.getenv('DB_NAME', 'football_tracker'),
            'user': os.getenv('DB_USER', 'football_user'),
            'password': os.getenv('DB_PASSWORD', 'football_pass')
        }
    
    db.initialize_pool(**db_config)
    return db.connected

def get_database() -> DatabaseManager:
    """Get the global database manager instance"""
    return db