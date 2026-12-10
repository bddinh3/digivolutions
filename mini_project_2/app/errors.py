"""JSON error responses for the whole API, and the status codes it returns.

Every failed request gets the same JSON shape, for example:
    {"status": 400, "error": "Bad Request", "message": "start_date must be a real date in YYYY-MM-DD format"}

Status codes the API returns (also listed in README.md):
    200 OK                     the request worked; a search that matches nothing is still 200, with count 0
    201 Created                a job post was created (4.3)
    400 Bad Request            the client sent something wrong: a missing or malformed parameter, a body that
                               is not a JSON object, a value of the wrong type, an unknown field, a value outside
                               an allowed list (degree, experience level, industry), or a range that runs backwards
    404 Not Found              the job, industry, or company named in the URL does not exist, or the route does not
    405 Method Not Allowed     the route exists, but not for that HTTP method
    500 Internal Server Error  an unexpected fault in our own code (logged on the server, never sent as a stack trace)
    503 Service Unavailable    MongoDB cannot be reached, so the request cannot be answered right now
"""

from http import HTTPStatus

from flask import jsonify, request
from pymongo.errors import ConnectionFailure
from werkzeug.exceptions import HTTPException

from app import app


# Task 4.1 - Error Handling and Status Codes (graded across the whole API)

class ApiError(Exception):
    """Raise this anywhere while handling a request to stop and reply with a JSON error."""

    def __init__(self, status, message):
        """status is the HTTP status code to send; message explains what went wrong."""
        super().__init__(message)
        self.status = status
        self.message = message


def error_response(status, message):
    """Build the JSON error body and status code that every endpoint uses."""
    return jsonify({"status": status, "error": HTTPStatus(status).phrase, "message": message}), status


@app.errorhandler(ApiError)
def handle_api_error(e):
    """Client mistakes our routes detect themselves (400 and 404)."""
    return error_response(e.status, e.message)


@app.errorhandler(HTTPException)
def handle_http_error(e):
    """Flask's own errors, such as an unknown route (404) or a wrong method (405), in the same JSON shape."""
    if e.code == 404:
        return error_response(404, f"There is no route {request.path}. README.md lists every route.")
    return error_response(e.code, e.description)


@app.errorhandler(ConnectionFailure)
def handle_database_down(e):
    """MongoDB is unreachable: not the client's fault, and not a bug either, so 503 instead of 500."""
    app.logger.error("MongoDB unreachable during %s %s: %s", request.method, request.path, e)
    return error_response(503, "The database is unavailable right now. Please try again later.")


@app.errorhandler(Exception)
def handle_unexpected_error(e):
    """Anything else is a fault in our code: log the full stack trace, but send the client only a clean message."""
    app.logger.exception("Unexpected error during %s %s", request.method, request.path)
    return error_response(500, "Something went wrong on our side. The error has been logged.")
