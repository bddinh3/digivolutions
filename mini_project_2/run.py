"""
CareerHub API entry point: starts the Flask server on port 5000.
Use `docker compose up -d`
"""

from app import app

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
