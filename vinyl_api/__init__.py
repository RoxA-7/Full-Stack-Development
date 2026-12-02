"""Flask application factory. Starting the API never imports or resets data."""
import os
from pathlib import Path
from flask import Flask, jsonify, request
from pymongo import MongoClient
from pymongo.errors import PyMongoError
from werkzeug.exceptions import HTTPException
from .common import APIError, database, query_arguments
from .catalogue import catalogue as catalogue_blueprint
from .auth import auth as auth_blueprint
from .writes import writes as writes_blueprint
from .statistics import statistics as statistics_blueprint
from .recommendations import recommendations as recommendations_blueprint
from .library import library as library_blueprint
from .artwork import DiscogsArtwork, artwork as artwork_blueprint


def create_app(config=None, *, db=None):
    app = Flask(__name__, static_folder=None)
    app.config.from_mapping(MONGO_URI=os.environ.get("MONGO_URI", "mongodb://127.0.0.1:27017"),
                            MONGO_DATABASE=os.environ.get("MONGO_DATABASE", "cw1_vinyl"), MAX_CONTENT_LENGTH=65536,
                            JWT_SECRET=os.environ.get("JWT_SECRET"),
                            JWT_SECRET_FILE=Path(__file__).resolve().parents[1] / ".secrets/jwt_secret.local",
                            JWT_TTL_SECONDS=3600, JWT_ISSUER="com661-vinyl-api",
                            JWT_AUDIENCE="com661-vinyl-client", DISCOGS_TOKEN=os.environ.get("DISCOGS_TOKEN"))
    if config:
        app.config.update(config)
    app.json.ensure_ascii = False
    app.json.sort_keys = False
    if db is None:
        client = MongoClient(app.config["MONGO_URI"], serverSelectionTimeoutMS=3000,
                             connectTimeoutMS=3000, socketTimeoutMS=10000, tz_aware=True)
        app.extensions["mongo_client"] = client
        db = client[app.config["MONGO_DATABASE"]]
    app.extensions["database"] = db
    app.register_blueprint(catalogue_blueprint)
    app.register_blueprint(auth_blueprint)
    app.register_blueprint(writes_blueprint)
    app.register_blueprint(statistics_blueprint)
    app.register_blueprint(recommendations_blueprint)
    app.register_blueprint(library_blueprint)
    app.extensions['discogs_artwork'] = DiscogsArtwork(app.config['DISCOGS_TOKEN'])
    app.register_blueprint(artwork_blueprint)

    @app.after_request
    def auth_headers(response):
        if (request.path.startswith(("/api/v1/auth/", "/api/v1/library"))
                or request.blueprint == 'artwork' or request.method in {"POST", "PUT", "PATCH", "DELETE"}):
            response.headers["Cache-Control"] = "no-store"
        if response.status_code == 401:
            response.headers["WWW-Authenticate"] = "Bearer"
        return response

    @app.get("/api/v1/health")
    def health():
        query_arguments(set())
        database().command("ping")
        return jsonify({"data": {"status": "ok", "database": "connected"}})

    @app.errorhandler(APIError)
    def invalid_request(error):
        return jsonify({"error": {"code": error.code, "message": error.message}}), error.status

    @app.errorhandler(HTTPException)
    def http_error(error):
        # Preserve important headers such as Allow on 405 responses.
        response = error.get_response()
        response.set_data(app.json.dumps({"error": {"code": error.name.upper().replace(" ", "_"),
                                                    "message": error.description}}))
        response.content_type = "application/json"
        return response

    @app.errorhandler(PyMongoError)
    def database_error(error):
        app.logger.warning("MongoDB request failed (%s)", type(error).__name__)
        return jsonify({"error": {"code": "DATABASE_UNAVAILABLE", "message": "Database is temporarily unavailable."}}), 503

    @app.errorhandler(Exception)
    def unexpected_error(error):
        app.logger.exception("Unexpected API failure")
        return jsonify({"error": {"code": "INTERNAL_ERROR", "message": "An unexpected server error occurred."}}), 500

    return app
