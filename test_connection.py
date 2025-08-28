#!/usr/bin/env python3
"""
Test PostgreSQL connection with your server configuration
"""

import psycopg2
import logging

# Set up logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Your PostgreSQL server configuration
DB_HOST = '192.168.1.23'
DB_PORT = 5432
DB_ADMIN_USER = 'postgres'
DB_ADMIN_PASS = 'korn5676'

def test_connection():
    """Test connection to your PostgreSQL server"""
    try:
        logger.info(f"Testing connection to PostgreSQL server at {DB_HOST}:{DB_PORT}...")
        
        # Test connection
        conn = psycopg2.connect(
            host=DB_HOST,
            port=DB_PORT,
            user=DB_ADMIN_USER,
            password=DB_ADMIN_PASS,
            database='postgres'
        )
        
        cursor = conn.cursor()
        cursor.execute("SELECT version()")
        version = cursor.fetchone()[0]
        
        logger.info("✅ Connection successful!")
        logger.info(f"PostgreSQL version: {version}")
        
        cursor.close()
        conn.close()
        
        return True
        
    except Exception as e:
        logger.error(f"❌ Connection failed: {str(e)}")
        logger.error("Please check:")
        logger.error("  1. PostgreSQL server is running")
        logger.error("  2. Server is accessible at 192.168.1.23:5432")
        logger.error("  3. User 'postgres' exists with password 'korn5676'")
        logger.error("  4. Firewall allows connections on port 5432")
        return False

if __name__ == "__main__":
    test_connection()