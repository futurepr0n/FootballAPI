# FootballTracker Database Migration

This document outlines the migration from JSON-based data storage to PostgreSQL database backend for the FootballTracker application.

## Overview

The migration addresses the core issue where the passing leaders card only shows 2 players instead of all preseason players with cumulative statistics. The database solution enables proper data aggregation across all games and seasons.

## Quick Start

### Prerequisites
- PostgreSQL server installed and running
- Python 3.7+ with venv
- Admin access to PostgreSQL (for initial setup)

### 1. Install Dependencies
```bash
pip install psycopg2-binary==2.9.7
```

### 2. Configure Database Connection
Set environment variables (optional - defaults provided):
```bash
export DB_HOST=localhost
export DB_PORT=5432
export DB_NAME=football_tracker
export DB_USER=football_user
export DB_PASSWORD=football_pass
export DB_ADMIN_USER=postgres
export DB_ADMIN_PASS=your_postgres_password
```

### 3. Run Automated Setup
```bash
python setup_database.py
```

This script will:
- Create database and user
- Execute database schema
- Migrate existing JSON data
- Verify the setup

### 4. Enable Database Mode
```bash
export USE_DATABASE=true
```

### 5. Start the New API
```bash
python enhanced_main_v3.py
```

The API will run on port 9001 and automatically use the database for all queries.

## Manual Setup (Alternative)

If the automated setup fails, follow these manual steps:

### 1. Create Database Manually
Connect to PostgreSQL as admin and run:
```sql
CREATE USER football_user WITH PASSWORD 'football_pass';
CREATE DATABASE football_tracker OWNER football_user;
GRANT ALL PRIVILEGES ON DATABASE football_tracker TO football_user;
```

### 2. Execute Schema
```bash
psql -h localhost -U football_user -d football_tracker -f database_schema.sql
```

### 3. Run Data Migration
```bash
python migrate_data.py
```

## Architecture Changes

### Before (JSON-based)
```
Scraper → CSV → JSON Files → API → Frontend
```
- Limited to 2 QB records due to incomplete aggregation
- Manual processing of comprehensive game files
- No proper cumulative statistics

### After (Database-based)
```
Scraper → PostgreSQL → API → Frontend
```
- All players with proper cumulative statistics
- Real-time queries with proper aggregation
- Indexed performance for fast leaderboards

## Database Schema

### Core Tables
- **teams**: NFL team information (32 teams)
- **players**: Player roster data with team relationships
- **games**: Game information (preseason, regular, playoffs)
- **player_game_stats**: Individual player statistics per game
- **team_game_stats**: Team-level statistics per game

### Key Views
- **player_passing_stats**: Cumulative passing statistics
- **player_rushing_stats**: Cumulative rushing statistics  
- **player_receiving_stats**: Cumulative receiving statistics

## API Changes

### Enhanced Endpoints
All existing endpoints now support both database and JSON fallback modes:

- `GET /api/leaderboards/passing` - Now returns ALL quarterbacks with cumulative stats
- `GET /api/leaderboards/rushing` - All rushing leaders across all games
- `GET /api/leaderboards/receiving` - All receiving leaders with proper aggregation
- `GET /api/games/recent` - Database-optimized game queries
- `GET /api/touchdowns/recent` - Touchdowns from player_game_stats table

### New Features
- **Data Source Indication**: API responses include `data_source` field ("database" or "json_fallback")
- **Performance Optimization**: Database queries with proper indexing
- **Real-time Updates**: Database enables live statistics updates

## Configuration Options

### Environment Variables
- `USE_DATABASE=true/false` - Enable database mode
- `FALLBACK_TO_JSON=true/false` - Allow JSON fallback if database unavailable
- `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD` - Database connection

### Migration Modes
1. **Database-First**: Primary mode with JSON fallback
2. **JSON-Only**: Legacy mode (set `USE_DATABASE=false`)
3. **Hybrid**: Database preferred with automatic fallback

## Testing the Migration

### 1. Verify Database Content
```sql
-- Check team data
SELECT COUNT(*) FROM teams; -- Should return 32

-- Check player data  
SELECT COUNT(*) FROM players WHERE position = 'QB'; -- Should show all QBs

-- Check cumulative passing stats
SELECT * FROM player_passing_stats ORDER BY passing_yards DESC LIMIT 10;
```

### 2. Test API Endpoints
```bash
# Test passing leaders (should show many more than 2 players)
curl http://localhost:9001/api/leaderboards/passing?limit=25

# Verify database mode
curl http://localhost:9001/health
# Should show: "database_enabled": true
```

### 3. Frontend Verification
- Navigate to FootballTracker dashboard
- Verify passing leaders card shows multiple players
- Check that statistics are cumulative across all games

## Migration Status

### ✅ Completed (Phase 1-3)
- [x] Database schema design
- [x] PostgreSQL connection layer
- [x] Data migration scripts
- [x] API endpoint refactoring
- [x] Database-first with JSON fallback

### 🔄 In Progress (Phase 4-6)
- [ ] Scraper updates for direct database writes
- [ ] Frontend updates to remove JSON file dependencies
- [ ] Production deployment and testing

## Troubleshooting

### Common Issues

#### 1. PostgreSQL Connection Failed
```bash
# Check if PostgreSQL is running
brew services list | grep postgresql
# or
systemctl status postgresql

# Test connection
psql -h localhost -U postgres -c "SELECT version();"
```

#### 2. Permission Denied
```bash
# Grant proper permissions
psql -U postgres -c "GRANT ALL PRIVILEGES ON DATABASE football_tracker TO football_user;"
```

#### 3. Data Migration Fails
```bash
# Check migration logs
tail -f migration.log

# Verify data files exist
ls -la /Users/futurepr0n/Development/Capping.Pro/Claude-Code/FootballData/data/
```

#### 4. API Returns Empty Results
- Check `USE_DATABASE` environment variable
- Verify database has data: `SELECT COUNT(*) FROM players;`
- Check API logs for connection errors

## Performance Benefits

### Before Migration
- Passing leaders: 2 players (incomplete JSON aggregation)
- Manual file processing required
- No real-time statistics

### After Migration  
- Passing leaders: All QBs with cumulative statistics
- Indexed queries for sub-second response times
- Real-time data updates possible
- Proper aggregation across all seasons

## Next Steps

1. **Phase 4**: Update FootballScraper to write directly to database
2. **Phase 5**: Remove JSON file dependencies from frontend
3. **Phase 6**: Production deployment with database backup strategy

## Support

For issues with the database migration:
1. Check the migration logs (`migration.log`, `api_v3.log`)
2. Verify PostgreSQL connection and permissions
3. Test with manual SQL queries to isolate issues
4. Use JSON fallback mode while troubleshooting database issues

The migration solves the core problem of incomplete passing statistics while providing a foundation for enhanced analytics and real-time data processing.