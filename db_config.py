#!/usr/bin/env python3
"""
Database configuration for FootballTracker PostgreSQL backend
Environment-based configuration with fallback defaults
"""

import os
from typing import Dict, Any

# Database connection configuration (for connection pools)
DB_CONFIG = {
    'host': os.getenv('DB_HOST', '192.168.1.23'),
    'port': int(os.getenv('DB_PORT', 5432)),
    'database': os.getenv('DB_NAME', 'football_tracker'),
    'user': os.getenv('DB_USER', 'football_user'),
    'password': os.getenv('DB_PASSWORD', 'football_pass'),
    'min_connections': int(os.getenv('DB_MIN_CONN', 2)),
    'max_connections': int(os.getenv('DB_MAX_CONN', 10))
}

# Basic connection config (for simple psycopg2 connections without pool parameters)
BASIC_DB_CONFIG = {
    'host': os.getenv('DB_HOST', '192.168.1.23'),
    'port': int(os.getenv('DB_PORT', 5432)),
    'database': os.getenv('DB_NAME', 'football_tracker'),
    'user': os.getenv('DB_USER', 'football_user'),
    'password': os.getenv('DB_PASSWORD', 'football_pass')
}

# Feature flags for migration
USE_DATABASE = os.getenv('USE_DATABASE', 'false').lower() == 'true'
FALLBACK_TO_JSON = os.getenv('FALLBACK_TO_JSON', 'true').lower() == 'true'

def get_db_config() -> Dict[str, Any]:
    """Get database configuration"""
    return DB_CONFIG.copy()

def is_database_enabled() -> bool:
    """Check if database mode is enabled"""
    return USE_DATABASE

def should_fallback_to_json() -> bool:
    """Check if JSON fallback is enabled"""
    return FALLBACK_TO_JSON