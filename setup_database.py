#!/usr/bin/env python3
"""
Database setup script for FootballTracker PostgreSQL migration
Creates database, tables, and runs initial data migration
"""

import os
import sys
import logging
import psycopg2
from psycopg2.extensions import ISOLATION_LEVEL_AUTOCOMMIT
from pathlib import Path
import subprocess
from migrate_data import run_migration_main

# Set up logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Database configuration
DB_HOST = os.getenv('DB_HOST', '192.168.1.23')
DB_PORT = os.getenv('DB_PORT', '5432')
DB_NAME = os.getenv('DB_NAME', 'football_tracker')
DB_USER = os.getenv('DB_USER', 'football_user')
DB_PASS = os.getenv('DB_PASSWORD', 'football_pass')
DB_ADMIN_USER = os.getenv('DB_ADMIN_USER', 'postgres')
DB_ADMIN_PASS = os.getenv('DB_ADMIN_PASS', 'korn5676')

def create_database_and_user():
    """Create the database and user (requires PostgreSQL admin access)"""
    try:
        logger.info("Connecting to PostgreSQL server...")
        
        # Connect as admin user
        admin_conn = psycopg2.connect(
            host=DB_HOST,
            port=DB_PORT,
            user=DB_ADMIN_USER,
            password=DB_ADMIN_PASS,
            database='postgres'
        )
        admin_conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
        admin_cursor = admin_conn.cursor()
        
        # Create user if not exists
        try:
            admin_cursor.execute(f"CREATE USER {DB_USER} WITH PASSWORD '{DB_PASS}';")
            logger.info(f"Created user: {DB_USER}")
        except psycopg2.errors.DuplicateObject:
            logger.info(f"User {DB_USER} already exists")
        
        # Create database if not exists
        try:
            admin_cursor.execute(f"CREATE DATABASE {DB_NAME} OWNER {DB_USER};")
            logger.info(f"Created database: {DB_NAME}")
        except psycopg2.errors.DuplicateDatabase:
            logger.info(f"Database {DB_NAME} already exists")
        
        # Grant permissions
        admin_cursor.execute(f"GRANT ALL PRIVILEGES ON DATABASE {DB_NAME} TO {DB_USER};")
        logger.info(f"Granted privileges to {DB_USER}")
        
        admin_cursor.close()
        admin_conn.close()
        
        return True
        
    except Exception as e:
        logger.error(f"Failed to create database/user: {str(e)}")
        logger.info("Manual database setup may be required. Run these commands as PostgreSQL admin:")
        logger.info(f"  CREATE USER {DB_USER} WITH PASSWORD '{DB_PASS}';")
        logger.info(f"  CREATE DATABASE {DB_NAME} OWNER {DB_USER};")
        logger.info(f"  GRANT ALL PRIVILEGES ON DATABASE {DB_NAME} TO {DB_USER};")
        return False

def execute_schema():
    """Execute the database schema creation script"""
    try:
        logger.info("Creating database schema...")
        
        # Connect to the new database
        conn = psycopg2.connect(
            host=DB_HOST,
            port=DB_PORT,
            user=DB_USER,
            password=DB_PASS,
            database=DB_NAME
        )
        cursor = conn.cursor()
        
        # Read and execute schema file
        schema_path = Path(__file__).parent / "database_schema.sql"
        
        if not schema_path.exists():
            raise FileNotFoundError(f"Schema file not found: {schema_path}")
        
        with open(schema_path, 'r') as f:
            schema_sql = f.read()
        
        # Execute the entire schema as a single transaction
        cursor.execute(schema_sql)
        conn.commit()
        
        cursor.close()
        conn.close()
        
        logger.info("Database schema created successfully")
        return True
        
    except Exception as e:
        logger.error(f"Failed to create schema: {str(e)}")
        return False

def run_data_migration():
    """Run the data migration script"""
    try:
        logger.info("Running data migration...")
        db_config = {
            'host': DB_HOST,
            'port': DB_PORT,
            'database': DB_NAME,
            'user': DB_USER,
            'password': DB_PASS
        }
        run_migration_main(db_config)
        logger.info("Data migration completed successfully")
        return True
    except Exception as e:
        logger.error(f"Failed to run data migration: {str(e)}")
        return False

def verify_setup():
    """Verify the database setup is working"""
    try:
        logger.info("Verifying database setup...")
        
        conn = psycopg2.connect(
            host=DB_HOST,
            port=DB_PORT,
            user=DB_USER,
            password=DB_PASS,
            database=DB_NAME
        )
        cursor = conn.cursor()
        
        # Check tables exist
        cursor.execute("""
        SELECT table_name FROM information_schema.tables 
        WHERE table_schema = 'public' AND table_type = 'BASE TABLE'
        ORDER BY table_name
        """)
        
        tables = [row[0] for row in cursor.fetchall()]
        expected_tables = ['teams', 'players', 'games', 'player_game_stats', 'team_game_stats']
        
        logger.info(f"Found tables: {', '.join(tables)}")
        
        for expected in expected_tables:
            if expected not in tables:
                logger.warning(f"Missing table: {expected}")
                return False
        
        # Check data counts
        for table in ['teams', 'players', 'games']:
            cursor.execute(f"SELECT COUNT(*) FROM {table}")
            count = cursor.fetchone()[0]
            logger.info(f"{table}: {count} records")
        
        cursor.close()
        conn.close()
        
        logger.info("Database setup verification successful!")
        return True
        
    except Exception as e:
        logger.error(f"Database verification failed: {str(e)}")
        return False

def main():
    """Main setup routine"""
    logger.info("=" * 60)
    logger.info("FootballTracker Database Setup")
    logger.info("=" * 60)
    
    # Check if PostgreSQL is available
    try:
        test_conn = psycopg2.connect(
            host=DB_HOST,
            port=DB_PORT,
            user=DB_ADMIN_USER,
            password=DB_ADMIN_PASS,
            database='postgres'
        )
        test_conn.close()
        logger.info("PostgreSQL server connection successful")
    except Exception as e:
        logger.error(f"Cannot connect to PostgreSQL server: {str(e)}")
        logger.error("Please ensure PostgreSQL is installed and running")
        logger.error(f"Connection details: host={DB_HOST}, port={DB_PORT}, user={DB_ADMIN_USER}")
        return False
    
    # Step 1: Create database and user
    logger.info("\nStep 1: Creating database and user...")
    if not create_database_and_user():
        logger.error("Database/user creation failed - continuing with schema setup")
    
    # Step 2: Create schema
    logger.info("\nStep 2: Creating database schema...")
    if not execute_schema():
        logger.error("Schema creation failed")
        return False
    
    # Step 3: Run data migration
    logger.info("\nStep 3: Running data migration...")
    if not run_data_migration():
        logger.error("Data migration failed")
        return False
    
    # Step 4: Verify setup
    logger.info("\nStep 4: Verifying setup...")
    if not verify_setup():
        logger.error("Setup verification failed")
        return False
    
    # Success!
    logger.info("\n" + "=" * 60)
    logger.info("✅ DATABASE SETUP COMPLETE!")
    logger.info("=" * 60)
    logger.info(f"Database: {DB_NAME}")
    logger.info(f"User: {DB_USER}")
    logger.info(f"Host: {DB_HOST}:{DB_PORT}")
    logger.info("\nTo enable database mode in the API, set:")
    logger.info("  export USE_DATABASE=true")
    logger.info("\nTo start the new API version:")
    logger.info("  python enhanced_main_v3.py")
    
    return True

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)