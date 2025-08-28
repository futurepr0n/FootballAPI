#!/bin/bash
# Environment setup for FootballTracker PostgreSQL migration
# Run with: source setup_env.sh

echo "🔧 Setting up environment variables for PostgreSQL at 192.168.1.23..."

# Database connection settings
export DB_HOST=192.168.1.23
export DB_PORT=5432
export DB_NAME=football_tracker
export DB_USER=football_user
export DB_PASSWORD=football_pass

# Admin credentials for setup
export DB_ADMIN_USER=postgres
export DB_ADMIN_PASS=korn5676

# Enable database mode
export USE_DATABASE=true
export FALLBACK_TO_JSON=true

echo "✅ Environment variables set:"
echo "   DB_HOST=$DB_HOST"
echo "   DB_PORT=$DB_PORT" 
echo "   DB_NAME=$DB_NAME"
echo "   DB_USER=$DB_USER"
echo "   DB_ADMIN_USER=$DB_ADMIN_USER"
echo "   USE_DATABASE=$USE_DATABASE"
echo ""
echo "🚀 Ready to run setup! Use these commands:"
echo "   python test_connection.py      # Test connection first"
echo "   python setup_database.py      # Run full setup"
echo "   python enhanced_main.py       # Start database-enabled API"