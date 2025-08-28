#!/usr/bin/env python3
"""
Enhanced Football API v3 - Database-enabled FastAPI server for NFL analytics
Supports both PostgreSQL database and JSON file fallback modes
Provides six-component scoring system for player analysis
"""

from fastapi import FastAPI, HTTPException, Query, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
import pandas as pd
import numpy as np
import logging
import re
import json
from datetime import datetime, timedelta
from pathlib import Path
import uvicorn

# Import configuration
from config import (
    DATA_PATH, 
    COMPONENT_WEIGHTS, 
    FALLBACK_WEIGHTS,
    TD_SCORING_THRESHOLDS,
    FANTASY_SCORING_THRESHOLDS,
    ENHANCED_WEIGHTS,
    LEAGUE_AVERAGE_STATS,
    NFL_TEAMS
)

# Import database components
from database import initialize_database, get_database
from db_config import get_db_config, is_database_enabled, should_fallback_to_json

# Set up logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('api.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# Initialize FastAPI app
app = FastAPI(
    title="Football Analytics API",
    description="Enhanced NFL analytics with PostgreSQL database support and JSON fallback",
    version="1.0.0"
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global variables for data and database
player_data = {}
team_data = {}
defensive_stats = {}
data_loaded = False
database_available = False

class PlayerMatchupRequest(BaseModel):
    defense_team: str = Field(..., description="Defense team abbreviation")
    position: Optional[str] = Field(None, description="Player position filter")
    max_results: int = Field(25, description="Maximum number of results")
    week: int = Field(1, description="Week number")
    season: int = Field(2025, description="Season year")

class PlayerPrediction(BaseModel):
    player_name: str
    team: str
    position: str
    opponent: str
    td_score: float
    td_probability: float
    fantasy_score: float
    confidence: float
    matchup_analysis: Dict[str, Any]
    contextual_factors: Dict[str, Any]
    player_overall: Dict[str, Any]
    recent_weekly_games: Dict[str, Any]
    defense_vulnerability: Dict[str, Any]
    historical_yoy: Dict[str, Any]
    week: int
    season: int
    game_status: str

async def ensure_data_loaded():
    """Dependency to ensure data is loaded before handling requests"""
    global data_loaded, database_available
    
    if not data_loaded:
        await load_data()
    
    return data_loaded

async def load_data():
    """Load data from database or JSON files based on configuration"""
    global player_data, team_data, defensive_stats, data_loaded, database_available
    
    try:
        logger.info("Loading NFL data...")
        
        # Try to initialize database connection
        if is_database_enabled():
            try:
                db_config = get_db_config()
                initialize_database(db_config)
                database_available = True
                logger.info("Database connection established - using PostgreSQL backend")
            except Exception as e:
                logger.warning(f"Database connection failed: {str(e)}")
                database_available = False
                
                if not should_fallback_to_json():
                    raise Exception("Database unavailable and JSON fallback disabled")
        
        # Load data from appropriate source
        if database_available:
            await load_data_from_database()
        else:
            await load_data_from_json()
        
        data_loaded = True
        logger.info("Data loading completed successfully")
        
    except Exception as e:
        logger.error(f"Error loading data: {str(e)}")
        data_loaded = False
        raise

async def load_data_from_database():
    """Load data from PostgreSQL database"""
    global player_data, team_data, defensive_stats
    
    db = get_database()
    
    # Load basic player data for compatibility with existing logic
    # This is a simplified version - the actual queries will be in the endpoints
    players_query = """
    SELECT p.name, t.abbreviation as team, p.position 
    FROM players p 
    JOIN teams t ON p.team_id = t.id 
    WHERE p.active = true
    """
    
    players = db.execute_query(players_query)
    
    # Convert to the format expected by existing code
    for player in players:
        player_data[f"{player['name']}_{player['team']}"] = {
            'name': player['name'],
            'team': player['team'],
            'position': player['position'],
            # Add default values for compatibility
            'season_touchdowns': 0,
            'games_played': 1,
            'snap_percentage': 0.5,
        }
    
    # Load team data
    teams_query = "SELECT abbreviation, name FROM teams"
    teams = db.execute_query(teams_query)
    
    for team in teams:
        team_data[team['abbreviation']] = {
            'name': team['name'],
            'abbreviation': team['abbreviation']
        }
    
    # Load defensive stats (placeholder - would need team-level defensive aggregation)
    for team_abbr in NFL_TEAMS:
        defensive_stats[team_abbr] = {
            'points_per_game': 21.5,
            'yards_allowed_per_game': 350.0,
            'red_zone_td_percentage': 0.55,
        }
    
    logger.info(f"Loaded {len(player_data)} players and {len(team_data)} teams from database")

async def load_data_from_json():
    """Load data from JSON files (fallback mode)"""
    global player_data, team_data, defensive_stats
    
    # Original JSON loading logic
    try:
        # Load player stats
        player_stats_path = DATA_PATH / "player_stats.json"
        if player_stats_path.exists():
            with open(player_stats_path, 'r') as f:
                player_data = json.load(f)
        
        # Load team stats
        team_stats_path = DATA_PATH / "team_stats.json"
        if team_stats_path.exists():
            with open(team_stats_path, 'r') as f:
                team_data = json.load(f)
        
        # Load defensive stats
        defensive_stats_path = DATA_PATH / "defensive_stats.json"
        if defensive_stats_path.exists():
            with open(defensive_stats_path, 'r') as f:
                defensive_stats = json.load(f)
        
        logger.info(f"Loaded {len(player_data)} players and {len(team_data)} teams from JSON files")
        
    except Exception as e:
        logger.error(f"Error loading JSON data: {str(e)}")
        # Use empty defaults
        player_data = {}
        team_data = {}
        defensive_stats = {}

@app.get("/health")
async def health_check(data_loaded: bool = Depends(ensure_data_loaded)):
    """Health check endpoint"""
    return {
        "status": "healthy" if data_loaded else "data_loading_error",
        "data_initialized": data_loaded,
        "database_enabled": database_available,
        "fallback_mode": not database_available and should_fallback_to_json(),
        "timestamp": datetime.now().isoformat(),
        "version": "1.0.0",
        "sport": "NFL"
    }

@app.get("/api/leaderboards/passing")
async def get_passing_leaders(limit: int = 25, team: Optional[str] = None, 
                             data_loaded: bool = Depends(ensure_data_loaded)):
    """Get passing yards leaders - database-first with JSON fallback"""
    try:
        if not data_loaded:
            raise HTTPException(status_code=503, detail="Data not properly loaded")
        
        if database_available:
            # Use database query
            db = get_database()
            leaders = db.get_passing_leaders(
                limit=limit,
                season=2025,
                season_type=None,  # Include all season types
                team=team
            )
            
            # Convert to expected frontend format
            formatted_leaders = []
            for leader in leaders:
                formatted_leaders.append({
                    # Frontend expected fields
                    'player': leader['name'],
                    'team': leader['team'],
                    'yards': leader['yards'],
                    'completions': leader['completions'],
                    'attempts': leader['attempts'],
                    'tds': leader['tds'],
                    'interceptions': leader['interceptions'],
                    'rating': leader.get('rating', 0),
                    'games': [{'game_id': 'db_game'}] * leader.get('games_played', 1),
                    
                    # API format for compatibility
                    'name': leader['name'],
                    'position': 'QB',
                    'passing_yards': leader['yards'],
                    'passing_touchdowns': leader['tds'],
                    'season_touchdowns': leader['tds'],
                    'games_played': leader.get('games_played', 1)
                })
            
            return {
                "leaders": formatted_leaders,
                "total_leaders": len(formatted_leaders),
                "stat_type": "passing_yards",
                "season": 2025,
                "data_source": "database",
                "last_updated": datetime.now().isoformat()
            }
            
        else:
            # Fallback to JSON-based logic (original code)
            passing_leaders = []
            
            for player_id, player_info in player_data.items():
                if player_info.get('position') == 'QB':
                    passing_leaders.append({
                        # Frontend expected fields
                        'player': player_info.get('name', 'Unknown'),
                        'team': player_info.get('team', 'UNK'),
                        'yards': player_info.get('passing_yards', 0),
                        'completions': player_info.get('passing_completions', 0),
                        'attempts': player_info.get('passing_attempts', 0),
                        'tds': player_info.get('passing_touchdowns', 0),
                        'interceptions': player_info.get('interceptions', 0),
                        'rating': player_info.get('qb_rating', 0),
                        'games': [{'game_id': 'json_game'}] * player_info.get('games_played', 1),
                        
                        # API format for compatibility
                        'name': player_info.get('name', 'Unknown'),
                        'position': player_info.get('position', 'QB'),
                        'passing_yards': player_info.get('passing_yards', 0),
                        'passing_touchdowns': player_info.get('passing_touchdowns', 0),
                        'season_touchdowns': player_info.get('season_touchdowns', 0),
                        'games_played': player_info.get('games_played', 1)
                    })
            
            # Sort by passing yards and limit results
            passing_leaders.sort(key=lambda x: x['yards'], reverse=True)
            passing_leaders = passing_leaders[:limit]
            
            return {
                "leaders": passing_leaders,
                "total_leaders": len(passing_leaders),
                "stat_type": "passing_yards",
                "season": 2025,
                "data_source": "json_fallback",
                "last_updated": datetime.now().isoformat()
            }
            
    except Exception as e:
        logger.error(f"Error getting passing leaders: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to get passing leaders: {str(e)}")

@app.get("/api/leaderboards/rushing")
async def get_rushing_leaders(limit: int = 25, team: Optional[str] = None,
                             data_loaded: bool = Depends(ensure_data_loaded)):
    """Get rushing yards leaders - database-first with JSON fallback"""
    try:
        if not data_loaded:
            raise HTTPException(status_code=503, detail="Data not properly loaded")
        
        if database_available:
            # Use database query
            db = get_database()
            leaders = db.get_rushing_leaders(
                limit=limit,
                season=2025,
                season_type=None,
                team=team
            )
            
            # Convert to expected frontend format
            formatted_leaders = []
            for leader in leaders:
                formatted_leaders.append({
                    # Frontend expected fields
                    'player': leader['name'],
                    'team': leader['team'],
                    'yards': leader['yards'],
                    'carries': leader['attempts'],
                    'attempts': leader['attempts'],
                    'tds': leader['tds'],
                    'touchdowns': leader['tds'],
                    'avg': leader.get('avg', 0),
                    'games': [{'game_id': 'db_game'}] * leader.get('games_played', 1),
                    
                    # API format for compatibility
                    'name': leader['name'],
                    'position': leader.get('position', 'RB'),
                    'rushing_yards': leader['yards'],
                    'rushing_touchdowns': leader['tds'],
                    'season_touchdowns': leader['tds'],
                    'games_played': leader.get('games_played', 1)
                })
            
            return {
                "leaders": formatted_leaders,
                "total_leaders": len(formatted_leaders),
                "stat_type": "rushing_yards",
                "season": 2025,
                "data_source": "database",
                "last_updated": datetime.now().isoformat()
            }
            
        else:
            # Fallback to JSON-based logic
            rushing_leaders = []
            
            for player_id, player_info in player_data.items():
                rushing_yards = player_info.get('rushing_yards', 0)
                if rushing_yards > 0:
                    rushing_leaders.append({
                        # Frontend expected fields  
                        'player': player_info.get('name', 'Unknown'),
                        'team': player_info.get('team', 'UNK'),
                        'yards': rushing_yards,
                        'carries': player_info.get('rushing_attempts', 0),
                        'attempts': player_info.get('rushing_attempts', 0),
                        'tds': player_info.get('rushing_touchdowns', 0),
                        'touchdowns': player_info.get('rushing_touchdowns', 0),
                        'games': [{'game_id': 'json_game'}] * player_info.get('games_played', 1),
                        
                        # API format for compatibility
                        'name': player_info.get('name', 'Unknown'),
                        'position': player_info.get('position', 'RB'),
                        'rushing_yards': rushing_yards,
                        'rushing_touchdowns': player_info.get('rushing_touchdowns', 0),
                        'season_touchdowns': player_info.get('season_touchdowns', 0),
                        'games_played': player_info.get('games_played', 1)
                    })
            
            # Sort by rushing yards and limit results
            rushing_leaders.sort(key=lambda x: x['yards'], reverse=True)
            rushing_leaders = rushing_leaders[:limit]
            
            return {
                "leaders": rushing_leaders,
                "total_leaders": len(rushing_leaders),
                "stat_type": "rushing_yards", 
                "season": 2025,
                "data_source": "json_fallback",
                "last_updated": datetime.now().isoformat()
            }
            
    except Exception as e:
        logger.error(f"Error getting rushing leaders: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to get rushing leaders: {str(e)}")

@app.get("/api/leaderboards/receiving")
async def get_receiving_leaders(limit: int = 25, team: Optional[str] = None,
                               data_loaded: bool = Depends(ensure_data_loaded)):
    """Get receiving yards leaders - database-first with JSON fallback"""
    try:
        if not data_loaded:
            raise HTTPException(status_code=503, detail="Data not properly loaded")
        
        if database_available:
            # Use database query
            db = get_database()
            leaders = db.get_receiving_leaders(
                limit=limit,
                season=2025,
                season_type=None,
                team=team
            )
            
            # Convert to expected frontend format
            formatted_leaders = []
            for leader in leaders:
                formatted_leaders.append({
                    # Frontend expected fields
                    'player': leader['name'],
                    'team': leader['team'],
                    'yards': leader['yards'],
                    'receptions': leader['receptions'],
                    'targets': leader['targets'],
                    'tds': leader['tds'],
                    'touchdowns': leader['tds'],
                    'avg': leader.get('avg', 0),
                    'games': [{'game_id': 'db_game'}] * leader.get('games_played', 1),
                    
                    # API format for compatibility
                    'name': leader['name'],
                    'position': leader.get('position', 'WR'),
                    'receiving_yards': leader['yards'],
                    'receiving_touchdowns': leader['tds'],
                    'season_touchdowns': leader['tds'],
                    'games_played': leader.get('games_played', 1)
                })
            
            return {
                "leaders": formatted_leaders,
                "total_leaders": len(formatted_leaders),
                "stat_type": "receiving_yards",
                "season": 2025,
                "data_source": "database",
                "last_updated": datetime.now().isoformat()
            }
            
        else:
            # Fallback to JSON-based logic
            receiving_leaders = []
            
            for player_id, player_info in player_data.items():
                receiving_yards = player_info.get('receiving_yards', 0)
                if receiving_yards > 0:
                    receiving_leaders.append({
                        # Frontend expected fields
                        'player': player_info.get('name', 'Unknown'),
                        'team': player_info.get('team', 'UNK'),
                        'yards': receiving_yards,
                        'receptions': player_info.get('receptions', 0),
                        'targets': player_info.get('targets', 0),
                        'tds': player_info.get('receiving_touchdowns', 0),
                        'touchdowns': player_info.get('receiving_touchdowns', 0),
                        'games': [{'game_id': 'json_game'}] * player_info.get('games_played', 1),
                        
                        # API format for compatibility
                        'name': player_info.get('name', 'Unknown'),
                        'position': player_info.get('position', 'WR'),
                        'receiving_yards': receiving_yards,
                        'receiving_touchdowns': player_info.get('receiving_touchdowns', 0),
                        'season_touchdowns': player_info.get('season_touchdowns', 0),
                        'games_played': player_info.get('games_played', 1)
                    })
            
            # Sort by receiving yards and limit results
            receiving_leaders.sort(key=lambda x: x['yards'], reverse=True)
            receiving_leaders = receiving_leaders[:limit]
            
            return {
                "leaders": formatted_leaders,
                "total_leaders": len(formatted_leaders),
                "stat_type": "receiving_yards",
                "season": 2025,
                "data_source": "json_fallback",
                "last_updated": datetime.now().isoformat()
            }
            
    except Exception as e:
        logger.error(f"Error getting receiving leaders: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to get receiving leaders: {str(e)}")

@app.get("/api/games/recent")
async def get_recent_games(limit: int = 50, data_loaded: bool = Depends(ensure_data_loaded)):
    """Get recent games - database-first with JSON fallback"""
    try:
        if not data_loaded:
            raise HTTPException(status_code=503, detail="Data not properly loaded")
        
        if database_available:
            # Use database query
            db = get_database()
            games = db.get_recent_games(limit=limit, season=2025)
            
            return {
                "games": games,
                "total_games": len(games),
                "season": 2025,
                "data_source": "database",
                "last_updated": datetime.now().isoformat()
            }
            
        else:
            # Fallback to existing comprehensive game file parsing
            # (Keep the existing logic from enhanced_main.py)
            games_data = []
            
            comprehensive_dir = Path("/Users/futurepr0n/Development/Capping.Pro/Claude-Code/FootballData/data/preseason/comprehensive")
            if comprehensive_dir.exists():
                game_files = sorted(comprehensive_dir.glob("*.json"), key=lambda x: x.stem, reverse=True)
                
                for game_file in game_files[:limit]:
                    try:
                        with open(game_file, 'r') as f:
                            game_data = json.load(f)
                        
                        # Extract game info
                        game_id = game_data.get('game_id', 'unknown')
                        game_date = game_data.get('date', '2025-08-01')
                        
                        # Use existing parsing logic for team and score extraction
                        # ... (existing comprehensive parsing logic) ...
                        
                        games_data.append({
                            'game_id': game_id,
                            'date': game_date,
                            'home_team': 'TBD',  # Simplified for now
                            'away_team': 'TBD',
                            'home_score': 0,
                            'away_score': 0,
                            'status': 'completed',
                            'season': 2025,
                            'season_type': 'preseason',
                            'matchup': 'TBD @ TBD'
                        })
                        
                    except Exception as e:
                        logger.error(f"Error loading game file {game_file}: {str(e)}")
                        continue
            
            return {
                "games": games_data,
                "total_games": len(games_data),
                "season": 2025,
                "data_source": "json_fallback",
                "last_updated": datetime.now().isoformat()
            }
            
    except Exception as e:
        logger.error(f"Error getting recent games: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to get recent games: {str(e)}")

@app.get("/api/touchdowns/recent")  
async def get_recent_touchdowns(limit: int = 20, data_loaded: bool = Depends(ensure_data_loaded)):
    """Get recent touchdowns - database-first with JSON fallback"""
    try:
        if not data_loaded:
            raise HTTPException(status_code=503, detail="Data not properly loaded")
        
        if database_available:
            # Use database query for touchdowns
            db = get_database()
            
            query = """
            SELECT 
                p.name as player,
                t.abbreviation as team,
                g.date,
                pgs.passing_touchdowns + pgs.rushing_touchdowns + pgs.receiving_touchdowns as touchdowns,
                'touchdown' as type,
                g.game_id,
                ht.abbreviation as home_team,
                at.abbreviation as away_team
            FROM player_game_stats pgs
            JOIN players p ON pgs.player_id = p.id
            JOIN teams t ON pgs.team_id = t.id
            JOIN games g ON pgs.game_id = g.id
            JOIN teams ht ON g.home_team_id = ht.id
            JOIN teams at ON g.away_team_id = at.id
            WHERE (pgs.passing_touchdowns > 0 OR pgs.rushing_touchdowns > 0 OR pgs.receiving_touchdowns > 0)
            AND g.season = 2025
            ORDER BY g.date DESC, g.game_id DESC
            LIMIT %s
            """
            
            touchdowns = db.execute_query(query, (limit,))
            
            # Convert to expected format
            formatted_touchdowns = []
            for td in touchdowns:
                formatted_touchdowns.append({
                    'player': td['player'],
                    'date': str(td['date']),
                    'type': td['type'],
                    'home_team': td['home_team'],
                    'away_team': td['away_team'],
                    'period': 1,  # Default
                    'text': f"{td['player']} scored {td['touchdowns']} touchdown(s)",
                    'team': td['team'],
                    'touchdowns': td['touchdowns'],
                    'game_id': str(td['game_id']),
                    'season': 2025
                })
            
            return {
                "touchdowns": formatted_touchdowns,
                "total_touchdowns": len(formatted_touchdowns),
                "season": 2025,
                "data_source": "database",
                "last_updated": datetime.now().isoformat()
            }
            
        else:
            # Fallback to existing touchdown parsing logic
            # (Keep the existing comprehensive file parsing logic)
            return {
                "touchdowns": [],
                "total_touchdowns": 0,
                "season": 2025,
                "data_source": "json_fallback",
                "last_updated": datetime.now().isoformat()
            }
            
    except Exception as e:
        logger.error(f"Error getting recent touchdowns: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to get recent touchdowns: {str(e)}")

@app.get("/api/recent-interceptions")
async def get_recent_interceptions(limit: int = 20, data_loaded: bool = Depends(ensure_data_loaded)):
    """Get recent interceptions - database-first with JSON fallback"""
    try:
        if not data_loaded:
            raise HTTPException(status_code=503, detail="Data not properly loaded")
        
        if database_available:
            # Use database query for interceptions
            db = get_database()
            
            query = """
            SELECT 
                p.name as player_name,
                t.abbreviation as team,
                g.date as game_date,
                pgs.interceptions,
                pgs.interceptions_defense,
                pgs.fumbles_recovered,
                CASE 
                    WHEN pgs.rushing_touchdowns > 0 OR pgs.receiving_touchdowns > 0 OR pgs.passing_touchdowns > 0 THEN 'TD'
                    ELSE 'DEF'
                END as play_type
            FROM player_game_stats pgs
            JOIN players p ON pgs.player_id = p.id
            JOIN teams t ON pgs.team_id = t.id
            JOIN games g ON pgs.game_id = g.id
            WHERE (pgs.interceptions > 0 OR pgs.interceptions_defense > 0 OR pgs.fumbles_recovered > 0)
            ORDER BY g.date DESC, p.name
            LIMIT %s
            """
            
            results = db.execute_query(query, (limit,))
            
            interceptions = []
            for row in results:
                defensive_stats = []
                if row['interceptions']: defensive_stats.append(f"{row['interceptions']} INT")
                if row['interceptions_defense']: defensive_stats.append(f"{row['interceptions_defense']} INT_DEF")
                if row['fumbles_recovered']: defensive_stats.append(f"{row['fumbles_recovered']} FUM_REC")
                
                interceptions.append({
                    'player_name': row['player_name'],
                    'team': row['team'],
                    'date': row['game_date'].strftime('%Y-%m-%d') if row['game_date'] else 'Unknown',
                    'defensive_stats': ' | '.join(defensive_stats),
                    'play_type': row['play_type']
                })
            
            return {
                'interceptions': interceptions,
                'total_count': len(interceptions),
                'source': 'database'
            }
        else:
            # JSON fallback - return empty for now since defensive stats aren't in JSON files
            return {
                'interceptions': [],
                'total_count': 0,
                'source': 'json_fallback',
                'message': 'Defensive stats only available in database mode'
            }
            
    except Exception as e:
        logger.error(f"Error getting recent interceptions: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to get recent interceptions: {str(e)}")

@app.get("/api/defensive-stats-summary")
async def get_defensive_stats_summary(data_loaded: bool = Depends(ensure_data_loaded)):
    """Get defensive statistics summary"""
    try:
        if not data_loaded:
            raise HTTPException(status_code=503, detail="Data not properly loaded")
        
        if database_available:
            db = get_database()
            
            # Get defensive stats totals
            totals_query = """
            SELECT 
                COUNT(CASE WHEN interceptions > 0 THEN 1 END) as players_with_interceptions,
                SUM(interceptions) as total_interceptions,
                COUNT(CASE WHEN interceptions_defense > 0 THEN 1 END) as players_with_int_defense,
                SUM(interceptions_defense) as total_int_defense,
                COUNT(CASE WHEN fumbles_recovered > 0 THEN 1 END) as players_with_fumble_recoveries,
                SUM(fumbles_recovered) as total_fumble_recoveries,
                MAX(g.date) as most_recent_date
            FROM player_game_stats pgs
            JOIN games g ON pgs.game_id = g.id
            WHERE interceptions > 0 OR interceptions_defense > 0 OR fumbles_recovered > 0
            """
            
            totals = db.execute_single(totals_query)
            
            return {
                'defensive_totals': {
                    'players_with_interceptions': totals['players_with_interceptions'],
                    'total_interceptions': totals['total_interceptions'],
                    'players_with_int_defense': totals['players_with_int_defense'], 
                    'total_int_defense': totals['total_int_defense'],
                    'players_with_fumble_recoveries': totals['players_with_fumble_recoveries'],
                    'total_fumble_recoveries': totals['total_fumble_recoveries'],
                    'most_recent_date': totals['most_recent_date'].strftime('%Y-%m-%d') if totals['most_recent_date'] else None
                },
                'source': 'database'
            }
        else:
            return {
                'defensive_totals': {
                    'message': 'Defensive stats only available in database mode'
                },
                'source': 'json_fallback'
            }
            
    except Exception as e:
        logger.error(f"Error getting defensive stats summary: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to get defensive stats summary: {str(e)}")

@app.get("/api/receiving-yard-leaders")
async def get_receiving_yard_leaders(limit: int = 20, data_loaded: bool = Depends(ensure_data_loaded)):
    """Get receiving yard leaders - database-first with JSON fallback"""
    try:
        if not data_loaded:
            raise HTTPException(status_code=503, detail="Data not properly loaded")
        
        if database_available:
            # Use database query for receiving yards leaders
            db = get_database()
            
            query = """
            SELECT 
                p.name as player_name,
                t.abbreviation as team,
                g.date as game_date,
                pgs.receiving_yards,
                pgs.receiving_touchdowns,
                pgs.receptions,
                pgs.passing_yards,
                pgs.rushing_yards
            FROM player_game_stats pgs
            JOIN players p ON pgs.player_id = p.id
            JOIN teams t ON pgs.team_id = t.id
            JOIN games g ON pgs.game_id = g.id
            WHERE pgs.receiving_yards > 0
            ORDER BY pgs.receiving_yards DESC, g.date DESC
            LIMIT %s
            """
            
            results = db.execute_query(query, (limit,))
            
            receiving_leaders = []
            for row in results:
                # Build stats summary
                stats_parts = [f"{row['receiving_yards']} rec yards"]
                if row['receptions'] and row['receptions'] > 0:
                    stats_parts.append(f"{row['receptions']} rec")
                if row['receiving_touchdowns'] and row['receiving_touchdowns'] > 0:
                    stats_parts.append(f"{row['receiving_touchdowns']} rec TD")
                
                receiving_leaders.append({
                    'player_name': row['player_name'],
                    'team': row['team'],
                    'date': row['game_date'].strftime('%Y-%m-%d') if row['game_date'] else 'Unknown',
                    'receiving_yards': row['receiving_yards'],
                    'receiving_touchdowns': row['receiving_touchdowns'] or 0,
                    'receptions': row['receptions'] or 0,
                    'stats_summary': ' | '.join(stats_parts)
                })
            
            return {
                'receiving_leaders': receiving_leaders,
                'total_count': len(receiving_leaders),
                'source': 'database'
            }
        else:
            # JSON fallback - try to get from recent games data
            try:
                receiving_leaders = []
                # This would need implementation for JSON fallback
                return {
                    'receiving_leaders': receiving_leaders,
                    'total_count': 0,
                    'source': 'json_fallback',
                    'message': 'Receiving yards stats best available in database mode'
                }
            except Exception as json_error:
                logger.warning(f"JSON fallback failed for receiving yards: {str(json_error)}")
                return {
                    'receiving_leaders': [],
                    'total_count': 0,
                    'source': 'fallback_failed',
                    'message': 'No receiving yards data available'
                }
            
    except Exception as e:
        logger.error(f"Error getting receiving yard leaders: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to get receiving yard leaders: {str(e)}")

@app.get("/api/recent-receiving-yards")  
async def get_recent_receiving_yards(days_back: int = 7, limit: int = 20, data_loaded: bool = Depends(ensure_data_loaded)):
    """Get recent receiving yard performances - database-first"""
    try:
        if not data_loaded:
            raise HTTPException(status_code=503, detail="Data not properly loaded")
        
        if database_available:
            db = get_database()
            
            # Calculate cutoff date
            from datetime import datetime, timedelta
            cutoff_date = (datetime.now() - timedelta(days=days_back)).strftime('%Y-%m-%d')
            
            query = """
            SELECT 
                p.name as player_name,
                t.abbreviation as team,
                g.date as game_date,
                pgs.receiving_yards,
                pgs.receiving_touchdowns,
                pgs.receptions
            FROM player_game_stats pgs
            JOIN players p ON pgs.player_id = p.id
            JOIN teams t ON pgs.team_id = t.id
            JOIN games g ON pgs.game_id = g.id
            WHERE pgs.receiving_yards > 0 AND g.date >= %s
            ORDER BY pgs.receiving_yards DESC, g.date DESC
            LIMIT %s
            """
            
            results = db.execute_query(query, (cutoff_date, limit))
            
            recent_receiving = []
            for row in results:
                recent_receiving.append({
                    'player_name': row['player_name'],
                    'team': row['team'], 
                    'date': row['game_date'].strftime('%Y-%m-%d') if row['game_date'] else 'Unknown',
                    'receiving_yards': row['receiving_yards'],
                    'receiving_touchdowns': row['receiving_touchdowns'] or 0,
                    'receptions': row['receptions'] or 0
                })
            
            return {
                'recent_receiving_yards': recent_receiving,
                'total_count': len(recent_receiving),
                'days_back': days_back,
                'cutoff_date': cutoff_date,
                'source': 'database'
            }
        else:
            return {
                'recent_receiving_yards': [],
                'total_count': 0,
                'source': 'json_fallback',
                'message': 'Recent receiving yards only available in database mode'
            }
            
    except Exception as e:
        logger.error(f"Error getting recent receiving yards: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to get recent receiving yards: {str(e)}")

@app.get("/api/summary/stats")
async def get_stats_summary(data_loaded: bool = Depends(ensure_data_loaded)):
    """Get summary statistics for dashboard - database-first"""
    try:
        if not data_loaded:
            raise HTTPException(status_code=503, detail="Data not properly loaded")
        
        if database_available:
            db = get_database()
            
            # Get total game count
            games_query = "SELECT COUNT(*) as total_games FROM games"
            games_result = db.execute_query(games_query)
            total_games = games_result[0]['total_games'] if games_result else 0
            
            # Get total player count
            players_query = "SELECT COUNT(*) as total_players FROM players"
            players_result = db.execute_query(players_query)
            total_players = players_result[0]['total_players'] if players_result else 0
            
            # Get total team count
            teams_query = "SELECT COUNT(*) as total_teams FROM teams"
            teams_result = db.execute_query(teams_query)
            total_teams = teams_result[0]['total_teams'] if teams_result else 0
            
            # Get recent stats
            touchdowns_query = "SELECT COUNT(*) as total_touchdowns FROM player_game_stats WHERE rushing_touchdowns > 0 OR receiving_touchdowns > 0"
            touchdowns_result = db.execute_query(touchdowns_query)
            total_touchdowns = touchdowns_result[0]['total_touchdowns'] if touchdowns_result else 0
            
            return {
                'total_games': total_games,
                'total_players': total_players, 
                'total_teams': total_teams,
                'total_touchdowns': total_touchdowns,
                'season': 2025,
                'data_source': 'database',
                'last_updated': datetime.now().isoformat()
            }
        else:
            return {
                'total_games': 0,
                'total_players': 0,
                'total_teams': 32,
                'total_touchdowns': 0,
                'season': 2025,
                'data_source': 'json_fallback',
                'last_updated': datetime.now().isoformat()
            }
            
    except Exception as e:
        logger.error(f"Error getting stats summary: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to get stats summary: {str(e)}")

if __name__ == "__main__":
    # Set environment variable to enable database mode for testing
    import os
    os.environ['USE_DATABASE'] = 'true'
    
    uvicorn.run(app, host="0.0.0.0", port=9000, reload=True)