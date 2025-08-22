#!/usr/bin/env python3
"""
Enhanced Football API - FastAPI server for NFL analytics and predictions
Based on BaseballAPI architecture but adapted for NFL touchdown and fantasy analysis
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
import json
from datetime import datetime, timedelta
from pathlib import Path
import uvicorn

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
    description="Enhanced NFL analytics and prediction engine with six-component scoring",
    version="2.0.0"
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, specify actual origins
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Pydantic models for requests/responses
class PlayerMatchupRequest(BaseModel):
    defense_team: str = Field(..., description="Opposing team abbreviation (e.g., 'SEA')")
    position: Optional[str] = Field(None, description="Position filter (QB, RB, WR, TE)")
    week: Optional[int] = Field(None, description="NFL week number (1-22)")
    season: Optional[int] = Field(None, description="NFL season year")
    include_confidence: bool = Field(True, description="Include data quality confidence scores")
    sort_by: str = Field("td_score", description="Sort field (td_score, fantasy_score, player_name)")
    max_results: int = Field(20, description="Maximum number of results")

class BatchAnalysisRequest(BaseModel):
    matchups: List[Dict[str, Any]] = Field(..., description="List of defense matchups to analyze")
    sort_by: str = Field("td_score", description="Sort field")
    limit: int = Field(50, description="Result limit")
    include_dashboard_context: bool = Field(True, description="Include dashboard enhancements")

class PlayerPrediction(BaseModel):
    player_name: str
    team: str
    position: str
    opponent: str
    
    # Core scores
    td_score: float = Field(..., description="Touchdown probability score (0-100)")
    td_probability: float = Field(..., description="Touchdown percentage probability")
    fantasy_score: float = Field(..., description="Fantasy points prediction")
    confidence: float = Field(..., description="Data quality confidence (0.0-1.0)")
    
    # Component breakdown
    matchup_analysis: float = Field(..., description="Coverage/matchup analysis (0-100)")
    contextual_factors: float = Field(..., description="Game script, weather, injuries (0-100)")
    player_overall: float = Field(..., description="Player quality metrics (0-100)")
    recent_weekly_games: float = Field(..., description="Recent form (0-100)")
    defense_vulnerability: float = Field(..., description="Defensive weakness (0-100)")
    historical_yoy: float = Field(..., description="Year-over-year trends (0-100)")
    
    # Additional context
    week: Optional[int] = None
    season: Optional[int] = None
    game_status: Optional[str] = None

# Global variables for data storage
player_data = {}
team_data = {}
defensive_stats = {}
data_initialized = False

def load_data():
    """Load and initialize all NFL data sources"""
    global player_data, team_data, defensive_stats, data_initialized
    
    try:
        logger.info("Loading NFL data...")
        
        # Load player statistics
        player_stats_path = DATA_PATH / 'stats' / 'player_stats.json'
        if player_stats_path.exists():
            with open(player_stats_path, 'r') as f:
                player_data = json.load(f)
            logger.info(f"Loaded {len(player_data)} player records")
        else:
            logger.warning(f"Player stats file not found: {player_stats_path}")
            player_data = {}
        
        # Load team statistics
        team_stats_path = DATA_PATH / 'stats' / 'team_stats.json'
        if team_stats_path.exists():
            with open(team_stats_path, 'r') as f:
                team_data = json.load(f)
            logger.info(f"Loaded {len(team_data)} team records")
        else:
            logger.warning(f"Team stats file not found: {team_stats_path}")
            team_data = {}
        
        # Load defensive statistics
        defense_stats_path = DATA_PATH / 'stats' / 'defensive_stats.json'
        if defense_stats_path.exists():
            with open(defense_stats_path, 'r') as f:
                defensive_stats = json.load(f)
            logger.info(f"Loaded {len(defensive_stats)} defensive records")
        else:
            logger.warning(f"Defensive stats file not found: {defense_stats_path}")
            defensive_stats = {}
        
        data_initialized = True
        logger.info("Data loading completed successfully")
        
    except Exception as e:
        logger.error(f"Error loading data: {str(e)}")
        data_initialized = False

def ensure_data_loaded():
    """Dependency to ensure data is loaded"""
    if not data_initialized:
        load_data()
    return data_initialized

def calculate_td_score(player_stats: Dict, defense_stats: Dict, contextual_data: Dict) -> Dict:
    """
    Calculate six-component TD score for a player
    
    Args:
        player_stats: Player statistics and metrics
        defense_stats: Opposing defense statistics
        contextual_data: Game context, weather, injuries, etc.
    
    Returns:
        Dict with component scores and overall TD prediction
    """
    try:
        # Component 1: Matchup Analysis (40%)
        matchup_score = calculate_matchup_analysis(player_stats, defense_stats)
        
        # Component 2: Contextual Factors (20%)
        contextual_score = calculate_contextual_factors(player_stats, contextual_data)
        
        # Component 3: Player Overall Quality (15%)
        player_quality = calculate_player_quality(player_stats)
        
        # Component 4: Recent Weekly Games (10%)
        recent_form = calculate_recent_form(player_stats)
        
        # Component 5: Defense Vulnerability (10%)
        defense_weakness = calculate_defense_vulnerability(defense_stats)
        
        # Component 6: Historical Year-over-Year (5%)
        yoy_trends = calculate_yoy_trends(player_stats)
        
        # Calculate weighted final score
        weights = COMPONENT_WEIGHTS
        final_score = (
            matchup_score * weights['matchup_analysis'] +
            contextual_score * weights['contextual_factors'] +
            player_quality * weights['player_overall'] +
            recent_form * weights['recent_weekly_games'] +
            defense_weakness * weights['defense_vulnerability'] +
            yoy_trends * weights['historical_yoy']
        )
        
        # Convert to probability (simple sigmoid transformation)
        td_probability = 1 / (1 + np.exp(-(final_score - 50) / 10)) * 100
        
        # Calculate confidence based on data completeness
        confidence = calculate_confidence(player_stats, defense_stats)
        
        return {
            'td_score': round(final_score, 2),
            'td_probability': round(td_probability, 2),
            'confidence': round(confidence, 3),
            'matchup_analysis': round(matchup_score, 2),
            'contextual_factors': round(contextual_score, 2),
            'player_overall': round(player_quality, 2),
            'recent_weekly_games': round(recent_form, 2),
            'defense_vulnerability': round(defense_weakness, 2),
            'historical_yoy': round(yoy_trends, 2)
        }
        
    except Exception as e:
        logger.error(f"Error calculating TD score: {str(e)}")
        return {
            'td_score': 50.0,
            'td_probability': 10.0,
            'confidence': 0.1,
            'matchup_analysis': 50.0,
            'contextual_factors': 50.0,
            'player_overall': 50.0,
            'recent_weekly_games': 50.0,
            'defense_vulnerability': 50.0,
            'historical_yoy': 50.0
        }

def calculate_matchup_analysis(player_stats: Dict, defense_stats: Dict) -> float:
    """Calculate matchup-specific analysis score"""
    try:
        base_score = 50.0
        
        # Position-specific matchup logic
        position = player_stats.get('position', 'WR')
        
        if position in ['WR', 'TE']:
            # Receiver vs coverage analysis
            target_share = player_stats.get('target_share', LEAGUE_AVERAGE_STATS['target_share'])
            reception_rate = player_stats.get('reception_rate', LEAGUE_AVERAGE_STATS['reception_rate'])
            red_zone_targets = player_stats.get('red_zone_target_share', LEAGUE_AVERAGE_STATS['red_zone_target_share'])
            
            # Defense pass coverage quality
            pass_defense_rank = defense_stats.get('pass_defense_rank', 16)  # Average ranking
            
            # Higher target share and red zone usage = better score
            target_bonus = (target_share - LEAGUE_AVERAGE_STATS['target_share']) * 200
            reception_bonus = (reception_rate - LEAGUE_AVERAGE_STATS['reception_rate']) * 100
            red_zone_bonus = (red_zone_targets - LEAGUE_AVERAGE_STATS['red_zone_target_share']) * 150
            
            # Better matchup vs worse pass defense
            defense_penalty = (pass_defense_rank - 16) * 1.5
            
            base_score += target_bonus + reception_bonus + red_zone_bonus - defense_penalty
            
        elif position == 'RB':
            # Running back vs run defense analysis
            carries_per_game = player_stats.get('carries_per_game', LEAGUE_AVERAGE_STATS['carries_per_game'])
            yards_per_carry = player_stats.get('yards_per_carry', LEAGUE_AVERAGE_STATS['yards_per_carry'])
            goal_line_carries = player_stats.get('goal_line_carries', 0.5)
            
            # Defense run stopping ability
            run_defense_rank = defense_stats.get('run_defense_rank', 16)
            
            carry_bonus = (carries_per_game - LEAGUE_AVERAGE_STATS['carries_per_game']) * 2
            efficiency_bonus = (yards_per_carry - LEAGUE_AVERAGE_STATS['yards_per_carry']) * 10
            goal_line_bonus = goal_line_carries * 20
            
            defense_penalty = (run_defense_rank - 16) * 1.5
            
            base_score += carry_bonus + efficiency_bonus + goal_line_bonus - defense_penalty
        
        return max(0, min(100, base_score))
        
    except Exception as e:
        logger.error(f"Error in matchup analysis: {str(e)}")
        return 50.0

def calculate_contextual_factors(player_stats: Dict, contextual_data: Dict) -> float:
    """Calculate contextual factors score"""
    try:
        base_score = 50.0
        
        # Game script projection
        game_script = contextual_data.get('projected_game_script', 'neutral')
        if game_script == 'positive':
            base_score += 15  # Favorable game flow
        elif game_script == 'negative':
            base_score -= 10  # Unfavorable game flow
        
        # Weather conditions (for outdoor games)
        weather = contextual_data.get('weather_conditions', 'good')
        if weather == 'dome' or weather == 'good':
            base_score += 5
        elif weather == 'poor':
            base_score -= 15
        
        # Injury status
        injury_status = player_stats.get('injury_status', 'healthy')
        if injury_status == 'questionable':
            base_score -= 20
        elif injury_status == 'doubtful':
            base_score -= 40
        
        # Recent performance trend
        performance_trend = player_stats.get('recent_trend', 'stable')
        if performance_trend == 'improving':
            base_score += 10
        elif performance_trend == 'declining':
            base_score -= 10
        
        return max(0, min(100, base_score))
        
    except Exception as e:
        logger.error(f"Error in contextual factors: {str(e)}")
        return 50.0

def calculate_player_quality(player_stats: Dict) -> float:
    """Calculate player overall quality metrics"""
    try:
        base_score = 50.0
        
        # Snap percentage (usage)
        snap_pct = player_stats.get('snap_percentage', LEAGUE_AVERAGE_STATS['snap_percentage'])
        snap_bonus = (snap_pct - LEAGUE_AVERAGE_STATS['snap_percentage']) * 100
        
        # Season touchdown rate
        season_tds = player_stats.get('season_touchdowns', 0)
        games_played = player_stats.get('games_played', 1)
        td_rate = season_tds / games_played if games_played > 0 else 0
        
        td_bonus = (td_rate - LEAGUE_AVERAGE_STATS['touchdowns_per_game']) * 50
        
        # Position-specific quality metrics
        position = player_stats.get('position', 'WR')
        if position in ['WR', 'TE']:
            yards_per_target = player_stats.get('yards_per_target', LEAGUE_AVERAGE_STATS['yards_per_target'])
            efficiency_bonus = (yards_per_target - LEAGUE_AVERAGE_STATS['yards_per_target']) * 5
        else:
            efficiency_bonus = 0
        
        base_score += snap_bonus + td_bonus + efficiency_bonus
        
        return max(0, min(100, base_score))
        
    except Exception as e:
        logger.error(f"Error in player quality: {str(e)}")
        return 50.0

def calculate_recent_form(player_stats: Dict) -> float:
    """Calculate recent weekly performance trends"""
    try:
        base_score = 50.0
        
        # Recent games performance vs season average
        recent_tds = player_stats.get('recent_touchdowns', 0)
        recent_games = player_stats.get('recent_games_count', 3)
        
        if recent_games > 0:
            recent_td_rate = recent_tds / recent_games
            season_td_rate = player_stats.get('season_touchdowns', 0) / max(1, player_stats.get('games_played', 1))
            
            if season_td_rate > 0:
                recent_vs_season = (recent_td_rate / season_td_rate - 1) * 100
                base_score += recent_vs_season
        
        # Recent target/carry trends
        recent_usage = player_stats.get('recent_usage_trend', 0)  # Positive = increasing
        base_score += recent_usage * 10
        
        return max(0, min(100, base_score))
        
    except Exception as e:
        logger.error(f"Error in recent form: {str(e)}")
        return 50.0

def calculate_defense_vulnerability(defense_stats: Dict) -> float:
    """Calculate defensive vulnerability to TDs"""
    try:
        base_score = 50.0
        
        # Points allowed per game (higher = more vulnerable)
        points_allowed = defense_stats.get('points_per_game', 21.0)
        league_avg_points = 21.0  # Approximate league average
        
        vulnerability_bonus = (points_allowed - league_avg_points) * 2
        
        # Red zone defense efficiency (lower = more vulnerable)
        red_zone_def_pct = defense_stats.get('red_zone_td_percentage', 0.55)
        league_avg_rz = 0.55  # Approximate league average
        
        rz_vulnerability = (league_avg_rz - red_zone_def_pct) * 100
        
        # Turnovers forced (higher = less vulnerable for offense)
        turnovers_forced = defense_stats.get('turnovers_per_game', 1.0)
        turnover_penalty = (turnovers_forced - 1.0) * 10
        
        base_score += vulnerability_bonus + rz_vulnerability - turnover_penalty
        
        return max(0, min(100, base_score))
        
    except Exception as e:
        logger.error(f"Error in defense vulnerability: {str(e)}")
        return 50.0

def calculate_yoy_trends(player_stats: Dict) -> float:
    """Calculate year-over-year performance trends"""
    try:
        base_score = 50.0
        
        # Compare current season to last season
        current_td_rate = player_stats.get('season_touchdowns', 0) / max(1, player_stats.get('games_played', 1))
        last_year_td_rate = player_stats.get('last_season_td_rate', current_td_rate)
        
        if last_year_td_rate > 0:
            yoy_change = (current_td_rate / last_year_td_rate - 1) * 100
            base_score += yoy_change * 0.5  # Modest impact
        
        # Age factor (prime years vs declining)
        age = player_stats.get('age', 26)
        if 24 <= age <= 28:
            base_score += 5  # Prime years
        elif age >= 32:
            base_score -= 5  # Potential decline
        
        return max(0, min(100, base_score))
        
    except Exception as e:
        logger.error(f"Error in YoY trends: {str(e)}")
        return 50.0

def calculate_confidence(player_stats: Dict, defense_stats: Dict) -> float:
    """Calculate confidence score based on data completeness"""
    try:
        confidence_factors = []
        
        # Player data completeness
        required_player_fields = ['target_share', 'reception_rate', 'snap_percentage', 'season_touchdowns']
        player_completeness = sum(1 for field in required_player_fields if field in player_stats) / len(required_player_fields)
        confidence_factors.append(player_completeness)
        
        # Defense data completeness
        required_defense_fields = ['points_per_game', 'red_zone_td_percentage']
        defense_completeness = sum(1 for field in required_defense_fields if field in defense_stats) / len(required_defense_fields)
        confidence_factors.append(defense_completeness)
        
        # Sample size (games played)
        games_played = player_stats.get('games_played', 0)
        sample_size_score = min(1.0, games_played / 8.0)  # Full confidence at 8+ games
        confidence_factors.append(sample_size_score)
        
        return sum(confidence_factors) / len(confidence_factors)
        
    except Exception as e:
        logger.error(f"Error calculating confidence: {str(e)}")
        return 0.5

@app.get("/health")
async def health_check(data_loaded: bool = Depends(ensure_data_loaded)):
    """Health check endpoint"""
    return {
        "status": "healthy" if data_loaded else "data_loading_error",
        "data_initialized": data_loaded,
        "timestamp": datetime.now().isoformat(),
        "version": "2.0.0",
        "sport": "NFL"
    }

@app.post("/analyze/player-vs-defense")
async def analyze_player_vs_defense(
    request: PlayerMatchupRequest,
    data_loaded: bool = Depends(ensure_data_loaded)
):
    """
    Analyze players vs specific defense with six-component scoring
    """
    try:
        if not data_loaded:
            raise HTTPException(status_code=503, detail="Data not properly loaded")
        
        defense_team = request.defense_team.upper()
        if defense_team not in NFL_TEAMS:
            raise HTTPException(status_code=400, detail=f"Invalid team abbreviation: {defense_team}")
        
        # Get defense stats
        defense_stats_for_team = defensive_stats.get(defense_team, {})
        
        # Get players to analyze (filter by position if specified)
        players_to_analyze = []
        for player_id, player_info in player_data.items():
            if request.position and player_info.get('position') != request.position:
                continue
            players_to_analyze.append((player_id, player_info))
        
        # Analyze each player
        predictions = []
        for player_id, player_info in players_to_analyze[:request.max_results]:
            try:
                # Prepare contextual data (placeholder - would be enhanced with real data)
                contextual_data = {
                    'projected_game_script': 'neutral',
                    'weather_conditions': 'good',
                    'week': request.week,
                    'season': request.season
                }
                
                # Calculate TD score
                td_analysis = calculate_td_score(player_info, defense_stats_for_team, contextual_data)
                
                # Calculate fantasy score (simple projection)
                fantasy_score = td_analysis['td_score'] * 0.8 + 20  # Base fantasy points + TD probability
                
                prediction = PlayerPrediction(
                    player_name=player_info.get('name', 'Unknown'),
                    team=player_info.get('team', 'UNK'),
                    position=player_info.get('position', 'UNK'),
                    opponent=defense_team,
                    td_score=td_analysis['td_score'],
                    td_probability=td_analysis['td_probability'],
                    fantasy_score=round(fantasy_score, 2),
                    confidence=td_analysis['confidence'],
                    matchup_analysis=td_analysis['matchup_analysis'],
                    contextual_factors=td_analysis['contextual_factors'],
                    player_overall=td_analysis['player_overall'],
                    recent_weekly_games=td_analysis['recent_weekly_games'],
                    defense_vulnerability=td_analysis['defense_vulnerability'],
                    historical_yoy=td_analysis['historical_yoy'],
                    week=request.week,
                    season=request.season,
                    game_status='scheduled'
                )
                
                predictions.append(prediction)
                
            except Exception as e:
                logger.error(f"Error analyzing player {player_id}: {str(e)}")
                continue
        
        # Sort results
        if request.sort_by == "td_score":
            predictions.sort(key=lambda x: x.td_score, reverse=True)
        elif request.sort_by == "fantasy_score":
            predictions.sort(key=lambda x: x.fantasy_score, reverse=True)
        elif request.sort_by == "player_name":
            predictions.sort(key=lambda x: x.player_name)
        
        return {
            "defense_team": defense_team,
            "team_name": NFL_TEAMS.get(defense_team, "Unknown"),
            "total_players_analyzed": len(predictions),
            "predictions": [pred.dict() for pred in predictions],
            "analysis_timestamp": datetime.now().isoformat(),
            "week": request.week,
            "season": request.season
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in player vs defense analysis: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Analysis failed: {str(e)}")

@app.get("/")
async def root():
    """Root endpoint with API information"""
    return {
        "name": "Football Analytics API",
        "version": "2.0.0",
        "description": "Enhanced NFL analytics and prediction engine",
        "sport": "NFL",
        "features": [
            "Six-component TD scoring system",
            "Fantasy points prediction",
            "Confidence scoring",
            "Defensive matchup analysis",
            "Player vs coverage analysis"
        ],
        "endpoints": {
            "health": "/health",
            "player_analysis": "/analyze/player-vs-defense",
            "batch_analysis": "/analyze/batch-predictions"
        }
    }

if __name__ == "__main__":
    # Load data on startup
    load_data()
    
    # Start the server
    uvicorn.run(
        "enhanced_main:app",
        host="0.0.0.0",
        port=9000,  # Football API on port 9000, Baseball API on port 8000
        reload=True,
        log_level="info"
    )