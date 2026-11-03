"""Run the development API on localhost; no database writes on startup."""
import argparse
from vinyl_api import create_app

app = create_app()

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=5001)
    args = parser.parse_args()
    if not 1024 <= args.port <= 65535:
        parser.error("port must be between 1024 and 65535")
    try:
        # No automatic reloader, no public binding, no debugger exposed.
        app.run(host="127.0.0.1", port=args.port, debug=False)
    finally:
        app.extensions["mongo_client"].close()
