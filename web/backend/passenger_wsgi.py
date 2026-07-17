"""
Passenger WSGI entry point for cPanel Python App deployment.
Place this in the root of your Python app in cPanel.
"""
import sys, os

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "backend"))

from app import app as application
