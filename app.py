import os

from dotenv import load_dotenv
from flask import Flask, jsonify, render_template

import wmata

load_dotenv()

app = Flask(__name__)

# Build the circuit->SeqNum lookup tables once at startup.
# This calls StandardRoutes once and caches the result in wmata._route_map.
with app.app_context():
    wmata.build_route_map()


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/trains")
def api_trains():
    """
    Proxy endpoint: fetches live TrainPositions from WMATA server-side
    (API key never leaves the server) and returns processed JSON.
    """
    try:
        raw = wmata.fetch_train_positions()
        trains = wmata.parse_trains(raw)
        stations = [
            {"code": s["code"], "name": s["name"], "short": s["short"]}
            for s in wmata.STATIONS
        ]
        return jsonify({"status": "ok", "trains": trains, "stations": stations})
    except Exception as e:
        app.logger.error("WMATA API error: %s", e)
        return jsonify({"status": "error", "message": str(e), "trains": []}), 502


if __name__ == "__main__":
    debug = os.environ.get("FLASK_DEBUG", "false").lower() == "true"
    app.run(host="0.0.0.0", port=5001, debug=debug)
