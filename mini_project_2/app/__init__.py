"""CareerHub Flask app: creates the app, sets how responses are turned into JSON, and loads the routes."""

from datetime import datetime

from flask import Flask
from flask.json.provider import DefaultJSONProvider


class CareerHubJSON(DefaultJSONProvider):
    """JSON settings for every response: keep fields in schema order and send dates as "YYYY-MM-DD"
    (Flask's default would be "Sat, 01 Mar 2025 00:00:00 GMT")."""

    sort_keys = False

    @staticmethod
    def default(o):
        """Turn a value JSON can't hold into one it can: dates become "YYYY-MM-DD", the rest use Flask's rules."""
        if isinstance(o, datetime):
            return o.strftime("%Y-%m-%d")
        return DefaultJSONProvider.default(o)


app = Flask(__name__)
app.json = CareerHubJSON(app)

from app import errors, routes  # imported after `app` exists, because both modules use it
