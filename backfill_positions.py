#!/usr/bin/env python3
"""
Position Backfill Script for FootballTracker Database
Infers player positions from their game statistics and updates the players table
"""

import os
import sys
import logging
import psycopg2
from psycopg2.extensions import ISOLATION_LEVEL_AUTOCOMMIT
from pathlib import Path
from db_config import BASIC_DB_CONFIG

# Set up logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class PositionBackfiller:
    def __init__(self):
        self.conn = None
        self.cursor = None
    
    def connect_to_database(self):
        """Connect to the PostgreSQL database"""
        try:
            self.conn = psycopg2.connect(**BASIC_DB_CONFIG)
            self.cursor = self.conn.cursor()
            logger.info("Connected to database successfully")
            return True
        except Exception as e:
            logger.error(f"Failed to connect to database: {str(e)}")
            return False
    
    def infer_position_from_stats(self, player_stats: dict) -> str:
        """Infer player position from their statistical performance"""
        
        # Extract stats with defaults
        passing_yards = player_stats.get('passing_yards', 0) or 0
        passing_attempts = player_stats.get('passing_attempts', 0) or 0
        rushing_yards = player_stats.get('rushing_yards', 0) or 0
        rushing_attempts = player_stats.get('rushing_attempts', 0) or 0
        receiving_yards = player_stats.get('receiving_yards', 0) or 0
        receptions = player_stats.get('receptions', 0) or 0
        targets = player_stats.get('targets', 0) or 0
        field_goals_made = player_stats.get('field_goals_made', 0) or 0
        punts = player_stats.get('punts', 0) or 0
        tackles = player_stats.get('tackles', 0) or 0
        sacks = player_stats.get('sacks', 0) or 0
        interceptions_defense = player_stats.get('interceptions_defense', 0) or 0
        
        # Position inference logic with priority
        
        # 1. Specialists (most specific)
        if field_goals_made > 0:
            return 'K'
        
        if punts > 0:
            return 'P'
        
        # 2. Quarterbacks (high passing stats)
        if passing_attempts >= 3 or passing_yards >= 50:
            return 'QB'
        
        # 3. Defensive players (defensive stats)
        if tackles >= 2 or sacks > 0 or interceptions_defense > 0:
            return 'DEF'
        
        # 4. Offensive skill positions
        if receiving_yards > 0 or receptions > 0 or targets > 0:
            # Wide receiver is most common receiving position
            return 'WR'
        
        if rushing_attempts >= 2 or rushing_yards >= 20:
            return 'RB'
        
        # 5. Default for players with minimal stats
        if passing_yards > 0 or passing_attempts > 0:
            return 'QB'
        elif rushing_yards > 0 or rushing_attempts > 0:
            return 'RB'
        
        # If no clear position, return None (keep NULL)
        return None
    
    def get_player_aggregated_stats(self, player_id: int) -> dict:
        """Get aggregated statistics for a player across all games"""
        query = """
        SELECT 
            SUM(passing_yards) as passing_yards,
            SUM(passing_attempts) as passing_attempts,
            SUM(rushing_yards) as rushing_yards,
            SUM(rushing_attempts) as rushing_attempts,
            SUM(receiving_yards) as receiving_yards,
            SUM(receptions) as receptions,
            SUM(targets) as targets,
            SUM(field_goals_made) as field_goals_made,
            SUM(punts) as punts,
            SUM(tackles) as tackles,
            SUM(sacks) as sacks,
            SUM(interceptions_defense) as interceptions_defense
        FROM player_game_stats 
        WHERE player_id = %s
        """
        
        self.cursor.execute(query, (player_id,))
        result = self.cursor.fetchone()
        
        if result:
            columns = [desc[0] for desc in self.cursor.description]
            return dict(zip(columns, result))
        return {}
    
    def backfill_all_positions(self):
        """Backfill positions for all players with NULL positions"""
        try:
            # Get all players with NULL positions
            self.cursor.execute("""
            SELECT id, name FROM players 
            WHERE position IS NULL
            ORDER BY id
            """)
            
            null_position_players = self.cursor.fetchall()
            logger.info(f"Found {len(null_position_players)} players with NULL positions")
            
            if not null_position_players:
                logger.info("No players need position backfilling")
                return
            
            positions_assigned = {}
            players_processed = 0
            
            for player_id, player_name in null_position_players:
                # Get aggregated stats for this player
                player_stats = self.get_player_aggregated_stats(player_id)
                
                if not any(player_stats.values()):  # No stats at all
                    logger.debug(f"Skipping {player_name} (ID: {player_id}) - no statistics")
                    continue
                
                # Infer position from stats
                inferred_position = self.infer_position_from_stats(player_stats)
                
                if inferred_position:
                    # Update player position
                    update_query = "UPDATE players SET position = %s WHERE id = %s"
                    self.cursor.execute(update_query, (inferred_position, player_id))
                    
                    # Track assignments
                    positions_assigned[inferred_position] = positions_assigned.get(inferred_position, 0) + 1
                    
                    logger.debug(f"Assigned {player_name} -> {inferred_position}")
                
                players_processed += 1
                
                # Commit every 100 players
                if players_processed % 100 == 0:
                    self.conn.commit()
                    logger.info(f"Processed {players_processed}/{len(null_position_players)} players")
            
            # Final commit
            self.conn.commit()
            
            # Report results
            logger.info("Position backfilling completed!")
            logger.info(f"Players processed: {players_processed}")
            logger.info("Position assignments:")
            for position, count in sorted(positions_assigned.items()):
                logger.info(f"  {position}: {count} players")
            
            # Verify final counts
            self.cursor.execute("""
            SELECT 
                COUNT(CASE WHEN position IS NULL THEN 1 END) as null_count,
                COUNT(CASE WHEN position IS NOT NULL THEN 1 END) as assigned_count,
                COUNT(*) as total_count
            FROM players
            """)
            
            final_counts = self.cursor.fetchone()
            logger.info(f"Final status: {final_counts[1]} assigned, {final_counts[0]} NULL, {final_counts[2]} total")
            
        except Exception as e:
            logger.error(f"Error during position backfilling: {str(e)}")
            self.conn.rollback()
            raise
    
    def validate_positions(self):
        """Validate the assigned positions"""
        try:
            # Show position distribution
            self.cursor.execute("""
            SELECT position, COUNT(*) as count
            FROM players 
            WHERE position IS NOT NULL
            GROUP BY position
            ORDER BY count DESC
            """)
            
            positions = self.cursor.fetchall()
            logger.info("Position distribution:")
            for position, count in positions:
                logger.info(f"  {position}: {count} players")
            
            # Show sample players by position
            for position, _ in positions:
                self.cursor.execute("""
                SELECT p.name, t.abbreviation
                FROM players p
                JOIN teams t ON p.team_id = t.id
                WHERE p.position = %s
                LIMIT 3
                """, (position,))
                
                samples = self.cursor.fetchall()
                sample_names = [f"{name} ({team})" for name, team in samples]
                logger.info(f"  {position} examples: {', '.join(sample_names)}")
                
        except Exception as e:
            logger.error(f"Error during validation: {str(e)}")
    
    def close_connection(self):
        """Close database connection"""
        if self.cursor:
            self.cursor.close()
        if self.conn:
            self.conn.close()
        logger.info("Database connection closed")

def main():
    """Main execution function"""
    logger.info("=" * 60)
    logger.info("FootballTracker Position Backfill Script")
    logger.info("=" * 60)
    
    backfiller = PositionBackfiller()
    
    try:
        # Connect to database
        if not backfiller.connect_to_database():
            logger.error("Cannot connect to database. Exiting.")
            return False
        
        # Run backfill process
        logger.info("Starting position backfill process...")
        backfiller.backfill_all_positions()
        
        # Validate results
        logger.info("Validating position assignments...")
        backfiller.validate_positions()
        
        logger.info("=" * 60)
        logger.info("✅ Position backfill completed successfully!")
        logger.info("=" * 60)
        
        return True
        
    except Exception as e:
        logger.error(f"Position backfill failed: {str(e)}")
        return False
        
    finally:
        backfiller.close_connection()

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)