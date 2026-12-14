"""
WSGI config for HUMISENSE on cPanel/Passenger.

This module exposes the WSGI application as a module-level variable named application.
"""

import sys
import os

# Add the application directory to the path
sys.path.insert(0, os.path.dirname(__file__))

# Load environment variables before app is imported. app.py repeats this with
# the same HUMISENSE_ENV_FILE rule, so the two stay in agreement when the file
# lives outside the web root.
from dotenv import load_dotenv
env_path = os.environ.get('HUMISENSE_ENV_FILE') or os.path.join(
    os.path.dirname(os.path.abspath(__file__)), '.env')
if os.path.exists(env_path):
    load_dotenv(env_path)

# Import and create the Flask application
from app import app

# Application instance for Passenger
application = app
