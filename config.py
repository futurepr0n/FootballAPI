"""
Football API Configuration
Enhanced scoring system for NFL touchdown and fantasy analysis
Based on BaseballAPI architecture but adapted for football metrics
"""

import os
from pathlib import Path

# Determine environment
IS_PRODUCTION = os.environ.get('NODE_ENV') == 'production' or os.path.exists('/app')

# Get the base directory of FootballAPI
API_DIR = Path(__file__).parent

# Environment-aware data path resolution
def get_data_path():
    """Get the centralized data path from environment or defaults"""
    # First check for explicit environment variable
    if env_path := os.environ.get('FOOTBALL_DATA_PATH'):
        return Path(env_path).resolve()
    
    # Fallback to defaults based on environment
    if IS_PRODUCTION:
        return Path('/app/FootballData/data')
    else:
        # Development fallback - relative to FootballAPI
        return API_DIR.parent / 'FootballData' / 'data'

# Base data path using environment-aware resolution
DATA_PATH = get_data_path()

# NFL-specific scoring weights for six-component system
ENHANCED_WEIGHTS = {
    # Matchup analysis (40% component)
    'receiver_vs_coverage': 2.0,        # Highest weight - WR vs coverage type
    'qb_receiver_connection': 1.8,      # QB-WR chemistry importance
    'target_share_trend': 1.5,          # Target share trending
    'red_zone_usage': 2.2,              # Red zone target/carry importance
    
    # Contextual factors (20% component)
    'recent_performance_bonus': 1.5,    # Recent form importance
    'game_script_projection': 1.8,      # Game flow prediction
    'weather_conditions': 1.2,          # Weather impact on passing/kicking
    'injury_status': 2.0,               # Injury report significance
    
    # Player overall quality (15% component)
    'player_overall_reception_rate': 2.5,  # Catch rate for receivers
    'player_overall_yards_per_target': 1.8, # Efficiency metrics
    'player_overall_snap_percentage': 1.6,  # Usage rate
    'player_overall_air_yards_share': 1.4,  # Target quality
    
    # Recent weekly games (10% component)
    'recent_targets': 1.4,               # Recent target trends
    'recent_carries': 1.4,               # Recent carry trends
    'recent_snap_count': 1.2,            # Playing time trends
    'recent_red_zone_looks': 1.8,        # Recent scoring opportunities
    
    # Defense overall vulnerability (10% component)
    'defense_passing_yards_allowed': 1.6,  # Pass defense weakness
    'defense_rushing_yards_allowed': 1.6,  # Run defense weakness
    'defense_points_allowed': 1.4,         # Overall defensive weakness
    'defense_turnovers_forced': -1.0,      # Negative impact
    
    # Historical year-over-year (5% component)
    'player_yoy_targets': 1.2,           # Target trend vs last season
    'player_yoy_touchdowns': 1.4,        # TD trend vs last season
    'player_yoy_yards': 1.0,             # Yardage trend vs last season
}

# NFL position groups for analysis
NFL_POSITIONS = {
    'skill_positions': ['QB', 'RB', 'WR', 'TE'],
    'offensive_line': ['LT', 'LG', 'C', 'RG', 'RT'],
    'defensive_line': ['DE', 'DT', 'NT'],
    'linebackers': ['OLB', 'ILB', 'MLB'],
    'defensive_backs': ['CB', 'S', 'FS', 'SS'],
    'special_teams': ['K', 'P', 'LS']
}

# Scoring thresholds for TD predictions
TD_SCORING_THRESHOLDS = {
    'high_confidence': 75.0,      # Strong TD candidate
    'medium_confidence': 60.0,    # Moderate TD potential
    'low_confidence': 45.0,       # Weak TD potential
    'avoid': 30.0                 # Likely to underperform
}

# Fantasy scoring thresholds
FANTASY_SCORING_THRESHOLDS = {
    'must_start': 80.0,          # Elite play
    'strong_start': 65.0,        # Good play
    'flex_worthy': 50.0,         # Flex consideration
    'deep_league': 35.0,         # Deep league only
    'avoid': 25.0                # Avoid in all formats
}

# Component weights for six-component scoring system
COMPONENT_WEIGHTS = {
    'matchup_analysis': 0.40,     # 40% - Most important for NFL
    'contextual_factors': 0.20,   # 20% - Game script, weather, etc.
    'player_overall': 0.15,       # 15% - Player quality metrics
    'recent_weekly_games': 0.10,  # 10% - Recent form
    'defense_vulnerability': 0.10, # 10% - Defensive matchup
    'historical_yoy': 0.05        # 5% - Year-over-year trends
}

# Fallback weights when data is missing
FALLBACK_WEIGHTS = {
    'matchup_analysis': 0.25,     # Reduced when coverage data missing
    'contextual_factors': 0.20,   # Unchanged
    'player_overall': 0.25,       # Increased to compensate
    'recent_weekly_games': 0.15,  # Increased
    'defense_vulnerability': 0.15, # Increased
    'historical_yoy': 0.10        # Increased
}

# League average fallbacks for missing data
LEAGUE_AVERAGE_STATS = {
    'target_share': 0.12,         # 12% average target share
    'reception_rate': 0.65,       # 65% average catch rate
    'yards_per_target': 8.5,      # 8.5 yards per target
    'red_zone_target_share': 0.15, # 15% red zone target share
    'snap_percentage': 0.60,      # 60% snap share
    'carries_per_game': 12.0,     # RB carries per game
    'yards_per_carry': 4.3,       # Yards per carry
    'touchdowns_per_game': 0.8,   # TDs per game (all positions)
}

# Team abbreviation mapping
NFL_TEAMS = {
    'ARI': 'Arizona Cardinals',
    'ATL': 'Atlanta Falcons', 
    'BAL': 'Baltimore Ravens',
    'BUF': 'Buffalo Bills',
    'CAR': 'Carolina Panthers',
    'CHI': 'Chicago Bears',
    'CIN': 'Cincinnati Bengals',
    'CLE': 'Cleveland Browns',
    'DAL': 'Dallas Cowboys',
    'DEN': 'Denver Broncos',
    'DET': 'Detroit Lions',
    'GB': 'Green Bay Packers',
    'HOU': 'Houston Texans',
    'IND': 'Indianapolis Colts',
    'JAX': 'Jacksonville Jaguars',
    'KC': 'Kansas City Chiefs',
    'LV': 'Las Vegas Raiders',
    'LAC': 'Los Angeles Chargers',
    'LAR': 'Los Angeles Rams',
    'MIA': 'Miami Dolphins',
    'MIN': 'Minnesota Vikings',
    'NE': 'New England Patriots',
    'NO': 'New Orleans Saints',
    'NYG': 'New York Giants',
    'NYJ': 'New York Jets',
    'PHI': 'Philadelphia Eagles',
    'PIT': 'Pittsburgh Steelers',
    'SF': 'San Francisco 49ers',
    'SEA': 'Seattle Seahawks',
    'TB': 'Tampa Bay Buccaneers',
    'TEN': 'Tennessee Titans',
    'WAS': 'Washington Commanders'
}

# Debug information
if __name__ == "__main__":
    print(f"FootballAPI Configuration:")
    print(f"  Environment: {'Production' if IS_PRODUCTION else 'Development'}")
    print(f"  Data Path: {DATA_PATH}")
    print(f"  Data Path Exists: {DATA_PATH.exists()}")
    print(f"  Component Weights: {COMPONENT_WEIGHTS}")
    print(f"  TD Thresholds: {TD_SCORING_THRESHOLDS}")
    print(f"  Fantasy Thresholds: {FANTASY_SCORING_THRESHOLDS}")