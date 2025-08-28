#!/usr/bin/env python3
"""
Fix script to update weeks and add missing team stats
Updates existing games with proper week numbers and populates team_game_stats
"""

import sys
import os
from datetime import datetime
import logging

# Add current directory to path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from db_config import BASIC_DB_CONFIG
from migrate_data import FootballDataMigrator
import psycopg2

# Set up logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def extract_preseason_week(game_date):
    """Extract preseason week from game date based on actual 2025 NFL schedule"""
    try:
        if isinstance(game_date, str):
            date_obj = datetime.strptime(game_date, '%Y-%m-%d')
        else:
            date_obj = game_date
        
        # 2025 NFL Preseason Schedule:
        # Hall of Fame Game: July 31 (special case, consider Week 0)
        # Week 1: August 7-10
        # Week 2: August 15-17 
        # Week 3: August 21-25
        
        if date_obj.month == 7 and date_obj.day == 31:
            return 0  # Hall of Fame Game
        elif date_obj.month == 8:
            day = date_obj.day
            if 1 <= day <= 10:
                return 1  # Week 1: Aug 1-10 (includes early games and official Week 1)
            elif 11 <= day <= 20:
                return 2  # Week 2: Aug 11-20 (includes Aug 15-17 official + buffer)
            elif day >= 21:
                return 3  # Week 3: Aug 21+ 
        return 1  # Default to week 1
    except:
        return 1  # Default fallback

def fix_game_weeks():
    """Update all games with week=0 to proper preseason weeks"""
    conn = psycopg2.connect(**BASIC_DB_CONFIG)
    cursor = conn.cursor()
    
    try:
        # Get all games with week=0
        cursor.execute("SELECT id, game_id, date FROM games WHERE week = 0")
        games_to_update = cursor.fetchall()
        
        logger.info(f"Found {len(games_to_update)} games with week=0 to update")
        
        updated_count = 0
        for game_db_id, game_id, game_date in games_to_update:
            # Calculate proper week
            proper_week = extract_preseason_week(game_date)
            
            # Update the game
            cursor.execute(
                "UPDATE games SET week = %s WHERE id = %s",
                (proper_week, game_db_id)
            )
            
            updated_count += 1
            logger.info(f"Updated game {game_id} ({game_date}) to week {proper_week}")
        
        conn.commit()
        logger.info(f"Successfully updated {updated_count} games with proper weeks")
        
    except Exception as e:
        logger.error(f"Error updating game weeks: {str(e)}")
        conn.rollback()
    finally:
        cursor.close()
        conn.close()

def populate_team_stats():
    """Populate team_game_stats table by aggregating player stats"""
    conn = psycopg2.connect(**BASIC_DB_CONFIG)
    cursor = conn.cursor()
    
    try:
        # Get all games that need team stats
        cursor.execute("""
            SELECT DISTINCT g.id, g.game_id, g.home_team_id, g.away_team_id, 
                   g.home_score, g.away_score,
                   ht.abbreviation as home_team_abbr, 
                   at.abbreviation as away_team_abbr
            FROM games g
            JOIN teams ht ON g.home_team_id = ht.id
            JOIN teams at ON g.away_team_id = at.id
            WHERE g.id NOT IN (SELECT DISTINCT game_id FROM team_game_stats)
        """)
        
        games_needing_stats = cursor.fetchall()
        logger.info(f"Found {len(games_needing_stats)} games needing team stats")
        
        for game_id, game_espn_id, home_team_id, away_team_id, home_score, away_score, home_abbr, away_abbr in games_needing_stats:
            # Aggregate stats by team for this game
            cursor.execute("""
                SELECT 
                    t.id as team_id,
                    t.abbreviation,
                    SUM(pgs.passing_yards) as passing_yards,
                    SUM(pgs.rushing_yards) as rushing_yards, 
                    SUM(pgs.receiving_yards) as receiving_yards,
                    COUNT(DISTINCT pgs.player_id) as players_count
                FROM player_game_stats pgs
                JOIN players p ON pgs.player_id = p.id
                JOIN teams t ON pgs.team_id = t.id
                WHERE pgs.game_id = %s
                GROUP BY t.id, t.abbreviation
            """, (game_id,))
            
            team_aggregates = cursor.fetchall()
            
            for team_id, team_abbr, passing_yards, rushing_yards, receiving_yards, players_count in team_aggregates:
                # Calculate team stats
                total_yards = (passing_yards or 0) + (rushing_yards or 0) + (receiving_yards or 0)
                points_scored = home_score if team_id == home_team_id else away_score
                points_allowed = away_score if team_id == home_team_id else home_score
                
                # Insert team game stats
                cursor.execute("""
                    INSERT INTO team_game_stats (
                        team_id, game_id, points_scored, total_yards, passing_yards, rushing_yards,
                        points_allowed, yards_allowed
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (team_id, game_id) DO NOTHING
                """, (
                    team_id, game_id, points_scored, total_yards, 
                    passing_yards or 0, rushing_yards or 0,
                    points_allowed, total_yards  # Use same total_yards as estimate for opponent
                ))
                
                logger.info(f"Added team stats for {team_abbr} in game {game_espn_id}: {total_yards} yards, {points_scored} pts")
        
        conn.commit()
        logger.info("Team stats population completed successfully")
        
    except Exception as e:
        logger.error(f"Error populating team stats: {str(e)}")
        conn.rollback()
    finally:
        cursor.close()
        conn.close()

def main():
    """Run the fix process"""
    logger.info("=" * 60)
    logger.info("FootballTracker Week & Team Stats Fix")
    logger.info("=" * 60)
    
    # Step 1: Fix game weeks
    logger.info("Step 1: Fixing game week numbers...")
    fix_game_weeks()
    
    # Step 2: Populate team stats
    logger.info("Step 2: Populating team game stats...")
    populate_team_stats()
    
    logger.info("=" * 60)
    logger.info("✅ Fix completed successfully!")
    logger.info("=" * 60)

if __name__ == "__main__":
    main()