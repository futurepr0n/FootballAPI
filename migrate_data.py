#!/usr/bin/env python3
"""
Data migration script to transfer JSON data to PostgreSQL database
Migrates teams, players, games, and player statistics from FootballData JSON files
"""

import json
import os
import sys
import logging
from pathlib import Path
from datetime import datetime
from typing import Dict, Any, List
import re

# Add the current directory to Python path for imports
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from database import initialize_database, get_database

# Set up logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('migration.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

class FootballDataMigrator:
    """Migrates FootballTracker JSON data to PostgreSQL database"""
    
    def __init__(self, data_path: str, db_config: dict = None):
        self.data_path = Path(data_path)
        self.db_config = db_config
        self.db = None
        self.stats_processed = 0
        self.players_created = 0
        self.games_created = 0
        
    def initialize_database_connection(self):
        """Initialize database connection"""
        success = initialize_database(db_config=self.db_config)
        if not success:
            raise Exception("Failed to initialize database connection")
        
        self.db = get_database()
        logger.info("Database connection initialized successfully")
        
    def migrate_rosters(self):
        """Migrate player roster data from roster JSON files"""
        rosters_path = self.data_path / "rosters"
        
        if not rosters_path.exists():
            logger.warning(f"Rosters directory not found: {rosters_path}")
            return
        
        roster_files = list(rosters_path.glob("*_roster_2025.json"))
        logger.info(f"Found {len(roster_files)} roster files to process")
        
        for roster_file in roster_files:
            try:
                with open(roster_file, 'r') as f:
                    roster_data = json.load(f)
                
                team_abbr = roster_data.get('team')
                players = roster_data.get('players', [])
                
                logger.info(f"Processing {len(players)} players for {team_abbr}")
                
                for player in players:
                    player_name = player.get('name')
                    position = player.get('position')
                    jersey_number = player.get('jersey_number')
                    
                    if player_name and team_abbr:
                        player_id = self.db.get_or_create_player(
                            name=player_name,
                            team_abbreviation=team_abbr,
                            position=position,
                            jersey_number=jersey_number
                        )
                        
                        if player_id:
                            self.players_created += 1
                            
            except Exception as e:
                logger.error(f"Error processing roster file {roster_file}: {str(e)}")
        
        logger.info(f"Roster migration completed. Created/found {self.players_created} players")
    
    def migrate_games(self):
        """Migrate game data from weekly JSON files"""
        game_files = list(self.data_path.glob("week_*.json"))
        logger.info(f"Found {len(game_files)} game files to process")
        
        for game_file in game_files:
            try:
                with open(game_file, 'r') as f:
                    week_data = json.load(f)
                
                week = week_data.get('week')
                season = week_data.get('season', 2025)
                games = week_data.get('games', [])
                
                logger.info(f"Processing {len(games)} games for week {week}")
                
                for game in games:
                    game_id = game.get('id')
                    date = game.get('date')
                    home_team_data = game.get('home_team', {})
                    away_team_data = game.get('away_team', {})
                    
                    home_team = home_team_data.get('abbreviation')
                    away_team = away_team_data.get('abbreviation')
                    home_score = home_team_data.get('score', 0)
                    away_score = away_team_data.get('score', 0)
                    
                    # Determine season type based on week
                    if week <= 4:
                        season_type = 'preseason'
                    elif week <= 18:
                        season_type = 'regular'
                    else:
                        season_type = 'playoffs'
                    
                    if game_id and date and home_team and away_team:
                        db_game_id = self.db.get_or_create_game(
                            game_id=str(game_id),
                            date=date,
                            week=week,
                            season=season,
                            season_type=season_type,
                            home_team=home_team,
                            away_team=away_team,
                            home_score=home_score,
                            away_score=away_score
                        )
                        
                        if db_game_id:
                            self.games_created += 1
                            
            except Exception as e:
                logger.error(f"Error processing game file {game_file}: {str(e)}")
        
        logger.info(f"Game migration completed. Created/found {self.games_created} games")
    
    def migrate_player_stats(self):
        """Migrate player statistics from player stats JSON files"""
        player_stats_path = self.data_path / "player_stats"
        
        if not player_stats_path.exists():
            logger.warning(f"Player stats directory not found: {player_stats_path}")
            return
        
        stats_files = list(player_stats_path.glob("players_*.json"))
        logger.info(f"Found {len(stats_files)} player stats files to process")
        
        for stats_file in stats_files:
            try:
                with open(stats_file, 'r') as f:
                    stats_data = json.load(f)
                
                week = stats_data.get('week')
                season = stats_data.get('season', 2025)
                players = stats_data.get('players', {})
                
                logger.info(f"Processing stats for {len(players)} players in week {week}")
                
                for player_name, player_data in players.items():
                    team = player_data.get('team')
                    stats_categories = player_data.get('stats', {})
                    
                    if not team:
                        continue
                    
                    # Get or create player
                    player_id = self.db.get_or_create_player(
                        name=player_name,
                        team_abbreviation=team
                    )
                    
                    if not player_id:
                        logger.warning(f"Could not create/find player: {player_name}")
                        continue
                    
                    # Process each stat category
                    for stat_category, stat_records in stats_categories.items():
                        for stat_record in stat_records:
                            game_id = stat_record.get('game_id')
                            
                            if not game_id:
                                continue
                            
                            # Find the database game ID
                            db_game_result = self.db.execute_single(
                                "SELECT id FROM games WHERE game_id = %s",
                                (str(game_id),)
                            )
                            
                            if not db_game_result:
                                logger.warning(f"Game not found: {game_id}")
                                continue
                            
                            db_game_id = db_game_result['id']
                            team_id = self.db.get_team_id(team)
                            
                            # Convert stats based on category
                            converted_stats = self.convert_stats(stat_category, stat_record)
                            
                            if converted_stats:
                                success = self.db.upsert_player_game_stats(
                                    player_id=player_id,
                                    game_id=db_game_id,
                                    team_id=team_id,
                                    stats=converted_stats
                                )
                                
                                if success:
                                    self.stats_processed += 1
                                    
            except Exception as e:
                logger.error(f"Error processing stats file {stats_file}: {str(e)}")
        
        logger.info(f"Player stats migration completed. Processed {self.stats_processed} stat records")
    
    def convert_comprehensive_stats(self, stats: Dict[str, Any]) -> Dict[str, Any]:
        """Convert comprehensive game stats from numbered format to database format"""
        converted = {}
        
        try:
            # Based on analysis of comprehensive files, common stat mapping:
            # stats.0 = attempts (passing attempts or rushing attempts)  
            # stats.1 = yards (passing yards or rushing yards)
            # stats.2 = average (yards per attempt/carry)
            # stats.3 = touchdowns
            # stats.4 = net yards or completions (varies by position)
            # stats.5 = targets or receptions (for receivers)
            
            # Extract available stats
            attempts = stats.get('0', 0)
            yards = stats.get('1', 0)
            avg = stats.get('2', 0.0)
            tds = stats.get('3', 0)
            secondary_stat = stats.get('4', 0)
            targets_or_receptions = stats.get('5', 0)
            
            # Map based on the data pattern
            if attempts and yards:
                # Looks like passing or rushing stats
                if yards < 0 or (isinstance(yards, (int, float)) and yards < 50):
                    # Likely rushing stats (smaller yards, can be negative)
                    converted['rushing_attempts'] = int(attempts) if attempts else 0
                    converted['rushing_yards'] = int(yards) if yards else 0
                    converted['rushing_touchdowns'] = int(tds) if tds else 0
                    if attempts > 0:
                        converted['rushing_avg'] = round(float(yards) / float(attempts), 2) if attempts else 0.0
                else:
                    # Likely passing stats (larger yards, positive)
                    converted['passing_attempts'] = int(attempts) if attempts else 0
                    converted['passing_yards'] = int(yards) if yards else 0
                    converted['passing_touchdowns'] = int(tds) if tds else 0
                    converted['passing_completions'] = int(secondary_stat) if secondary_stat > 0 else 0
            elif targets_or_receptions:
                # Likely receiving stats
                converted['receptions'] = int(attempts) if attempts else 0
                converted['receiving_yards'] = int(yards) if yards else 0
                converted['receiving_touchdowns'] = int(tds) if tds else 0
                converted['targets'] = int(targets_or_receptions) if targets_or_receptions else 0
                if attempts > 0:
                    converted['receiving_avg'] = round(float(yards) / float(attempts), 2) if attempts else 0.0
            
        except (ValueError, TypeError) as e:
            logger.warning(f"Error converting comprehensive stats: {str(e)}")
            return {}
        
        return converted
    
    def convert_stats(self, category: str, stat_record: Dict[str, Any]) -> Dict[str, Any]:
        """Convert JSON stat record to database format based on category"""
        converted = {}
        
        try:
            if category == 'passing':
                # Parse completion/attempt format like "15/23"
                comp_att = stat_record.get('comp_att', '0/0')
                if '/' in comp_att:
                    completions, attempts = map(int, comp_att.split('/'))
                    converted['passing_completions'] = completions
                    converted['passing_attempts'] = attempts
                
                converted['passing_yards'] = int(stat_record.get('yds', 0))
                converted['passing_touchdowns'] = int(stat_record.get('td', 0))
                converted['interceptions'] = int(stat_record.get('int', 0))
                
                # Convert QB rating if available
                rating = stat_record.get('rate')
                if rating and str(rating).replace('.', '').isdigit():
                    converted['qb_rating'] = float(rating)
                
                # Parse longest pass
                longest = stat_record.get('long', 0)
                if longest:
                    converted['longest_pass'] = int(longest)
            
            elif category == 'rushing':
                converted['rushing_attempts'] = int(stat_record.get('att', 0))
                converted['rushing_yards'] = int(stat_record.get('yds', 0))
                converted['rushing_touchdowns'] = int(stat_record.get('td', 0))
                
                # Calculate average
                attempts = converted['rushing_attempts']
                yards = converted['rushing_yards']
                if attempts > 0:
                    converted['rushing_avg'] = round(yards / attempts, 2)
                
                longest = stat_record.get('long', 0)
                if longest:
                    converted['longest_rush'] = int(longest)
            
            elif category == 'receiving':
                converted['receptions'] = int(stat_record.get('rec', 0))
                converted['receiving_yards'] = int(stat_record.get('yds', 0))
                converted['receiving_touchdowns'] = int(stat_record.get('td', 0))
                converted['targets'] = int(stat_record.get('tgts', 0))
                
                # Calculate average
                receptions = converted['receptions']
                yards = converted['receiving_yards']
                if receptions > 0:
                    converted['receiving_avg'] = round(yards / receptions, 2)
                
                longest = stat_record.get('long', 0)
                if longest:
                    converted['longest_reception'] = int(longest)
            
            elif category == 'kicking':
                # Parse field goal format like "3/4"
                fg = stat_record.get('fg', '0/0')
                if '/' in fg:
                    made, attempted = map(int, fg.split('/'))
                    converted['field_goals_made'] = made
                    converted['field_goals_attempted'] = attempted
                    
                    if attempted > 0:
                        converted['field_goal_percentage'] = round((made / attempted) * 100, 2)
                
                # Parse extra points format
                xp = stat_record.get('xp', '0/0')
                if '/' in xp:
                    made, attempted = map(int, xp.split('/'))
                    converted['extra_points_made'] = made
                    converted['extra_points_attempted'] = attempted
                
                converted['longest_field_goal'] = int(stat_record.get('long', 0))
                converted['kicking_points'] = int(stat_record.get('pts', 0))
            
            elif category == 'punting':
                converted['punts'] = int(stat_record.get('punts', 0))
                converted['punt_yards'] = int(stat_record.get('yds', 0))
                
                avg = stat_record.get('avg')
                if avg and str(avg).replace('.', '').isdigit():
                    converted['punt_avg'] = float(avg)
                
                converted['longest_punt'] = int(stat_record.get('long', 0))
                converted['punts_inside_20'] = int(stat_record.get('i20', 0))
                
        except (ValueError, TypeError) as e:
            logger.warning(f"Error converting stats for {category}: {str(e)}")
            return {}
        
        return converted
    
    def process_scoring_plays(self, game_data: dict, db_game_id: int, game_id: str):
        """Process scoring plays to extract touchdown data"""
        try:
            # Extract positions for this game to use in scoring plays
            self._current_game_positions = self.extract_player_positions_from_boxscore(game_data)
            
            scoring_plays = game_data.get('box_score', {}).get('scoringPlays', [])
            
            if not scoring_plays:
                return
            
            touchdowns_found = 0
            
            for play in scoring_plays:
                play_type = play.get('type', {}).get('text', '')
                text = play.get('text', '')
                team_data = play.get('team', {})
                team_abbr = team_data.get('abbreviation', '')
                
                # Check if this is a touchdown play or defensive play
                is_touchdown = (any(keyword in play_type.lower() for keyword in ['touchdown', 'td']) or 
                               any(keyword in text.lower() for keyword in ['touchdown', 'td']))
                is_defensive = any(keyword in text.lower() for keyword in ['interception', 'fumble'])
                
                if not (is_touchdown or is_defensive):
                    continue
                
                if is_touchdown:
                    touchdowns_found += 1
                
                # Parse player name from scoring play description
                player_name = self.extract_player_from_scoring_play(text, play_type)
                
                if player_name and team_abbr:
                    # Create player with ESPN ID based on scoring play
                    espn_player_id = f"{player_name}_{team_abbr}"
                    
                    # Try to get position from box score extraction (use game-level player_positions if available)
                    inferred_position = None
                    if hasattr(self, '_current_game_positions'):
                        inferred_position = self._current_game_positions.get(player_name)
                    
                    player_id = self.db.get_or_create_player_with_espn_id(
                        name=player_name,
                        team_abbreviation=team_abbr,
                        espn_player_id=espn_player_id,
                        position=inferred_position
                    )
                    
                    if player_id:
                        team_id = self.db.get_team_id(team_abbr)
                        stats = {}
                        
                        # Determine play type and create appropriate stats
                        if is_touchdown:
                            stats = self.create_touchdown_stats(text, play_type)
                            play_description = f"touchdown: {play_type}"
                            
                            # Also add defensive stats for defensive touchdowns
                            if is_defensive:
                                defensive_stats = self.create_defensive_stats(text, play_type)
                                stats.update(defensive_stats)  # Merge defensive stats with touchdown stats
                                play_description += f" + defensive"
                                
                        elif is_defensive:
                            stats = self.create_defensive_stats(text, play_type)
                            play_description = f"defensive: {text}"
                        
                        if stats and team_id:
                            success = self.db.upsert_player_game_stats(
                                player_id=player_id,
                                game_id=db_game_id,
                                team_id=team_id,
                                stats=stats
                            )
                            
                            if success:
                                logger.info(f"Added {play_description} for {player_name} ({team_abbr})")
            
            defensive_plays = sum(1 for play in scoring_plays 
                                 if any(keyword in play.get('text', '').lower() for keyword in ['interception', 'fumble']))
            
            if touchdowns_found > 0 or defensive_plays > 0:
                logger.info(f"Processed {touchdowns_found} touchdowns and {defensive_plays} defensive plays from game {game_id}")
                
        except Exception as e:
            logger.error(f"Error processing scoring plays for game {game_id}: {str(e)}")
    
    def extract_player_from_scoring_play(self, text: str, play_type: str) -> str:
        """Extract player name from scoring play description"""
        try:
            # Common patterns in scoring plays:
            # "Demarcus Robinson 22 Yd pass from Tanner Mordecai"
            # "Jeff Wilson Jr. 5 Yd Rush"
            # "Curtis Robinson 32 Yd Interception Return"
            
            # Remove extra text after parentheses
            clean_text = text.split('(')[0].strip()
            
            if 'pass from' in clean_text.lower():
                # Receiving touchdown: "Player X Yd pass from QB"
                parts = clean_text.split(' ')
                # Find the player name (everything before the yardage)
                player_parts = []
                for part in parts:
                    if part.isdigit():  # Stop at yardage number
                        break
                    player_parts.append(part)
                return ' '.join(player_parts).strip()
                
            elif any(keyword in clean_text.lower() for keyword in ['rush', 'run']):
                # Rushing touchdown: "Player X Yd Rush"
                parts = clean_text.split(' ')
                player_parts = []
                for part in parts:
                    if part.isdigit():  # Stop at yardage number
                        break
                    player_parts.append(part)
                return ' '.join(player_parts).strip()
                
            elif 'return' in clean_text.lower():
                # Return touchdown: "Player X Yd Interception/Fumble Return"
                parts = clean_text.split(' ')
                player_parts = []
                for part in parts:
                    if part.isdigit():  # Stop at yardage number
                        break
                    player_parts.append(part)
                return ' '.join(player_parts).strip()
            
            else:
                # Generic case - take first part before digits
                parts = clean_text.split(' ')
                player_parts = []
                for part in parts:
                    if part.isdigit():
                        break
                    player_parts.append(part)
                return ' '.join(player_parts).strip()
                
        except Exception as e:
            logger.warning(f"Could not extract player from scoring play: {text} - {str(e)}")
            return None
    
    def create_touchdown_stats(self, text: str, play_type: str) -> dict:
        """Create player stats record for touchdown"""
        stats = {}
        
        try:
            # Determine touchdown type and set appropriate stat
            if 'pass' in text.lower() and 'from' in text.lower():
                stats['receiving_touchdowns'] = 1
                stats['receiving_yards'] = self.extract_yards_from_play(text)
            elif any(keyword in text.lower() for keyword in ['rush', 'run']):
                stats['rushing_touchdowns'] = 1  
                stats['rushing_yards'] = self.extract_yards_from_play(text)
            elif 'pass' in play_type.lower() and 'pass from' not in text.lower():
                # Passing touchdown (QB)
                stats['passing_touchdowns'] = 1
                stats['passing_yards'] = self.extract_yards_from_play(text)
            else:
                # Default to rushing if unclear
                stats['rushing_touchdowns'] = 1
                stats['rushing_yards'] = self.extract_yards_from_play(text)
            
            return stats
            
        except Exception as e:
            logger.warning(f"Could not create touchdown stats for: {text} - {str(e)}")
            return {}
    
    def create_defensive_stats(self, text: str, play_type: str) -> dict:
        """Create player stats record for defensive plays"""
        stats = {}
        
        try:
            text_lower = text.lower()
            
            # Check for interception
            if 'interception' in text_lower:
                stats['interceptions'] = 1
                # Use interceptions_defense if available for return yards
                stats['interceptions_defense'] = 1
            
            # Check for fumble recovery
            elif 'fumble' in text_lower:
                stats['fumbles_recovered'] = 1
            
            return stats
            
        except Exception as e:
            logger.warning(f"Could not create defensive stats for: {text} - {str(e)}")
            return {}
    
    def extract_yards_from_play(self, text: str) -> int:
        """Extract yardage from scoring play description"""
        try:
            import re
            # Look for pattern like "22 Yd" or "5 Yard"
            match = re.search(r'(\d+)\s*Y[ard]*', text, re.IGNORECASE)
            if match:
                return int(match.group(1))
            return 0
        except:
            return 0
    
    def infer_position_from_stats(self, stat_category: str, jersey: str = None) -> str:
        """Infer player position from statistical category"""
        # Priority-based position inference from ESPN statistical categories
        position_map = {
            'passing': 'QB',
            'rushing': 'RB', 
            'receiving': 'WR',  # Could be WR/TE, default to WR
            'defensive': 'DEF',
            'interceptions': 'DEF',
            'kicking': 'K',
            'punting': 'P',
            'kickReturns': 'RB',  # Usually RB/WR, default to RB
            'puntReturns': 'WR',  # Usually WR
            'fumbles': None  # Not position-specific, skip
        }
        
        # Handle jersey suffix hints
        if jersey:
            if jersey.endswith('O'):
                # Offensive player
                if stat_category == 'defensive':
                    return 'RB'  # Sometimes offensive players appear in defensive stats
            elif jersey.endswith('D'):
                # Defensive player
                return 'DEF'
            elif jersey.endswith('S'):
                # Special teams
                if stat_category == 'kicking':
                    return 'K'
                elif stat_category == 'punting':
                    return 'P'
        
        return position_map.get(stat_category)
    
    def extract_player_positions_from_boxscore(self, game_data: dict) -> dict:
        """Extract player positions from box score statistical categories"""
        position_mapping = {}
        
        try:
            box_score = game_data.get('box_score', {})
            players_data = box_score.get('boxscore', {}).get('players', [])
            
            for team_data in players_data:
                statistics = team_data.get('statistics', [])
                
                for stat_category in statistics:
                    stat_name = stat_category.get('name', '')
                    athletes = stat_category.get('athletes', [])
                    
                    for athlete_data in athletes:
                        athlete_info = athlete_data.get('athlete', {})
                        player_name = athlete_info.get('displayName', '')
                        jersey = athlete_info.get('jersey', '')
                        espn_id = athlete_info.get('id', '')
                        
                        if player_name:
                            # Infer position from statistical category
                            inferred_position = self.infer_position_from_stats(stat_name, jersey)
                            
                            if inferred_position:
                                # Use ESPN ID as primary key, fallback to name
                                player_key = espn_id if espn_id else player_name
                                
                                # Priority: QB > K/P > RB > WR > DEF (avoid overwriting with generic DEF)
                                current_position = position_mapping.get(player_key)
                                if not current_position or self._position_priority(inferred_position) > self._position_priority(current_position):
                                    position_mapping[player_key] = inferred_position
                                    
                                    logger.debug(f"Position mapping: {player_name} -> {inferred_position} (from {stat_name})")
            
            logger.info(f"Extracted positions for {len(position_mapping)} players from box score")
            return position_mapping
            
        except Exception as e:
            logger.warning(f"Error extracting positions from box score: {str(e)}")
            return {}
    
    def _position_priority(self, position: str) -> int:
        """Return priority value for position assignment (higher = more specific/important)"""
        priority_map = {
            'QB': 10,   # Quarterback is most specific
            'K': 9,     # Kicker is very specific
            'P': 9,     # Punter is very specific  
            'RB': 5,    # Running back is fairly specific
            'WR': 4,    # Wide receiver is common
            'DEF': 1,   # Defensive is generic
        }
        return priority_map.get(position, 0)
    
    def extract_preseason_week(self, game_date: str) -> int:
        """Extract preseason week from game date based on actual 2025 NFL schedule"""
        try:
            from datetime import datetime
            date_obj = datetime.strptime(game_date, '%Y-%m-%d')
            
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
    
    def process_team_game_stats(self, game_data: dict, db_game_id: int, home_team: str, away_team: str, home_score: int, away_score: int):
        """Extract and insert team-level statistics from game data"""
        try:
            # Get team IDs
            home_team_id = self.db.get_team_id(home_team)
            away_team_id = self.db.get_team_id(away_team)
            
            if not home_team_id or not away_team_id:
                logger.warning(f"Could not find team IDs for {home_team} or {away_team}")
                return
            
            # Extract team statistics from box score
            box_score = game_data.get('box_score', {})
            
            # Default team stats - we'll extract what we can from available data
            home_stats = {
                'points_scored': home_score,
                'points_allowed': away_score,
                'total_yards': 0,
                'passing_yards': 0, 
                'rushing_yards': 0,
                'first_downs': 0,
                'turnovers_forced': 0
            }
            
            away_stats = {
                'points_scored': away_score,
                'points_allowed': home_score,
                'total_yards': 0,
                'passing_yards': 0,
                'rushing_yards': 0, 
                'first_downs': 0,
                'turnovers_forced': 0
            }
            
            # Aggregate player stats by team for team totals
            player_stats = box_score.get('player_stats', {})
            for player_key, player_data in player_stats.items():
                player_team = player_data.get('team')
                stats = player_data.get('stats', {})
                
                # Convert stats to usable format
                converted_stats = self.convert_comprehensive_stats(stats)
                
                target_stats = None
                if player_team == home_team:
                    target_stats = home_stats
                elif player_team == away_team:
                    target_stats = away_stats
                
                if target_stats:
                    # Aggregate passing, rushing, receiving yards
                    target_stats['passing_yards'] += converted_stats.get('passing_yards', 0)
                    target_stats['rushing_yards'] += converted_stats.get('rushing_yards', 0)
                    
                    # Total yards = passing + rushing + receiving
                    target_stats['total_yards'] += (
                        converted_stats.get('passing_yards', 0) + 
                        converted_stats.get('rushing_yards', 0) +
                        converted_stats.get('receiving_yards', 0)
                    )
            
            # Insert team game stats
            self.insert_team_game_stats(db_game_id, home_team_id, home_stats)
            self.insert_team_game_stats(db_game_id, away_team_id, away_stats)
            
            logger.info(f"Processed team stats for {home_team} vs {away_team}")
            
        except Exception as e:
            logger.error(f"Error processing team stats: {str(e)}")
    
    def insert_team_game_stats(self, game_id: int, team_id: int, stats: dict):
        """Insert team game statistics into database"""
        try:
            insert_query = """
            INSERT INTO team_game_stats (
                team_id, game_id, points_scored, total_yards, passing_yards, rushing_yards,
                first_downs, points_allowed, yards_allowed, turnovers_forced
            ) VALUES (
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
            ) ON CONFLICT (team_id, game_id) 
            DO UPDATE SET
                points_scored = EXCLUDED.points_scored,
                total_yards = EXCLUDED.total_yards,
                passing_yards = EXCLUDED.passing_yards,
                rushing_yards = EXCLUDED.rushing_yards,
                first_downs = EXCLUDED.first_downs,
                points_allowed = EXCLUDED.points_allowed,
                yards_allowed = EXCLUDED.yards_allowed,
                turnovers_forced = EXCLUDED.turnovers_forced
            """
            
            params = (
                team_id, game_id, 
                stats.get('points_scored', 0),
                stats.get('total_yards', 0),
                stats.get('passing_yards', 0),
                stats.get('rushing_yards', 0),
                stats.get('first_downs', 0),
                stats.get('points_allowed', 0),
                stats.get('total_yards', 0),  # Use as opponent yards allowed
                stats.get('turnovers_forced', 0)
            )
            
            self.db.execute_update(insert_query, params)
            
        except Exception as e:
            logger.error(f"Error inserting team game stats: {str(e)}")
    
    def migrate_comprehensive_data(self):
        """Migrate data from comprehensive preseason game files"""
        comprehensive_path = Path("/Users/futurepr0n/Development/Capping.Pro/Claude-Code/FootballData/data/preseason/comprehensive")
        
        if not comprehensive_path.exists():
            logger.warning(f"Comprehensive data directory not found: {comprehensive_path}")
            return
        
        comprehensive_files = list(comprehensive_path.glob("*.json"))
        logger.info(f"Found {len(comprehensive_files)} comprehensive game files to process")
        
        for game_file in comprehensive_files:  # Process all files
            try:
                logger.info(f"Processing comprehensive file: {game_file.name}")
                
                with open(game_file, 'r') as f:
                    game_data = json.load(f)
                
                # Extract game info
                game_id = game_data.get('game_id')
                game_date = game_data.get('date')
                
                if not game_id or not game_date:
                    continue
                
                # Extract player positions from box score before processing players
                player_positions = self.extract_player_positions_from_boxscore(game_data)
                
                # Extract team info and create game record
                box_score = game_data.get('box_score', {})
                team_stats = box_score.get('team_stats', {})
                
                home_team = None
                away_team = None
                home_score = 0
                away_score = 0
                
                # Try old team_stats structure first
                if len(team_stats) == 2:
                    teams = list(team_stats.keys())
                    
                    for team_abbr, team_data in team_stats.items():
                        if team_data.get('home_away') == 'home':
                            home_team = team_abbr
                            home_score = team_data.get('score', 0)
                        else:
                            away_team = team_abbr
                            away_score = team_data.get('score', 0)
                
                # If team_stats is empty, try header.competitions structure
                elif not team_stats:
                    header = box_score.get('header', {})
                    competitions = header.get('competitions', [])
                    
                    if competitions:
                        competitors = competitions[0].get('competitors', [])
                        if len(competitors) >= 2:
                            for competitor in competitors:
                                team = competitor.get('team', {})
                                team_abbr = team.get('abbreviation', '')
                                score = int(competitor.get('score', 0))
                                home_away = competitor.get('homeAway', '').lower()
                                
                                if home_away == 'home':
                                    home_team = team_abbr
                                    home_score = score
                                else:
                                    away_team = team_abbr
                                    away_score = score
                
                # Create game if we have both teams
                if home_team and away_team:
                        # Extract preseason week from date
                        preseason_week = self.extract_preseason_week(game_date)
                        
                        # Create game record
                        db_game_id = self.db.get_or_create_game(
                            game_id=game_id,
                            date=game_date,
                            week=preseason_week,
                            season=2025,
                            season_type='preseason',
                            home_team=home_team,
                            away_team=away_team,
                            home_score=home_score,
                            away_score=away_score
                        )
                        
                        if db_game_id:
                            logger.info(f"Created game: {game_id} - {away_team} @ {home_team} (Week {preseason_week})")
                            
                            # Extract player stats from comprehensive box score
                            box_score = game_data.get('box_score', {})
                            player_stats = box_score.get('player_stats', {})
                            
                            logger.info(f"Found {len(player_stats)} players in game {game_id}")
                            
                            # ALSO process scoring plays for touchdown data
                            self.process_scoring_plays(game_data, db_game_id, game_id)
                            
                            # Process team statistics
                            self.process_team_game_stats(game_data, db_game_id, home_team, away_team, home_score, away_score)
                            
                            for player_key, player_data in player_stats.items():
                                player_name = player_data.get('name')
                                player_team = player_data.get('team')
                                jersey_number = player_data.get('jersey', '').replace('O', '')  # Remove 'O' suffix
                                stats = player_data.get('stats', {})
                                
                                if not player_name or not player_team:
                                    continue
                                
                                # Use the player_key as unique ESPN player ID (format: "Name_Team")
                                espn_player_id = player_key
                                
                                # Get inferred position for this player
                                inferred_position = player_positions.get(espn_player_id) or player_positions.get(player_name)
                                
                                # Get or create player with ESPN ID and position
                                player_id = self.db.get_or_create_player_with_espn_id(
                                    name=player_name,
                                    team_abbreviation=player_team,
                                    espn_player_id=espn_player_id,
                                    position=inferred_position,
                                    jersey_number=int(jersey_number) if jersey_number.isdigit() else None
                                )
                                
                                if player_id and stats and db_game_id:
                                    # Convert stats based on the data we have
                                    converted_stats = self.convert_comprehensive_stats(stats)
                                    team_id = self.db.get_team_id(player_team)
                                    
                                    if converted_stats and team_id:
                                        success = self.db.upsert_player_game_stats(
                                            player_id=player_id,
                                            game_id=db_game_id,
                                            team_id=team_id,
                                            stats=converted_stats
                                        )
                                        
                                        if success:
                                            self.stats_processed += 1
                
            except Exception as e:
                logger.error(f"Error processing comprehensive file {game_file}: {str(e)}")
    
    def run_migration(self):
        """Run the complete data migration process"""
        logger.info("Starting FootballTracker data migration to PostgreSQL")
        
        try:
            # Initialize database
            self.initialize_database_connection()
            
            # Skip fake roster data migration - only use comprehensive real data
            logger.info("SKIPPING fake roster data - using only real comprehensive data")
            
            # Step 1: Migrate comprehensive data (creates real players and games)
            logger.info("Step 1: Migrating comprehensive preseason data with real NFL players...")
            self.migrate_comprehensive_data()
            
            # Step 2: Migrate additional game data (if any)
            logger.info("Step 2: Migrating additional game data...")
            self.migrate_games()
            
            # Step 3: Migrate player statistics (if any additional stats files exist)
            logger.info("Step 3: Migrating additional player statistics...")
            self.migrate_player_stats()
            
            # Summary
            logger.info("=" * 60)
            logger.info("MIGRATION SUMMARY")
            logger.info("=" * 60)
            logger.info(f"Players created/found: {self.players_created}")
            logger.info(f"Games created/found: {self.games_created}")
            logger.info(f"Player stats processed: {self.stats_processed}")
            logger.info("Migration completed successfully!")
            
        except Exception as e:
            logger.error(f"Migration failed: {str(e)}")
            raise
        
        finally:
            if self.db:
                self.db.close_pool()

def run_migration_main(db_config: dict = None):
    # Path to FootballData directory
    data_path = "/Users/futurepr0n/Development/Capping.Pro/Claude-Code/FootballData/data"
    
    migrator = FootballDataMigrator(data_path, db_config)
    migrator.run_migration()

if __name__ == "__main__":
    run_migration_main()