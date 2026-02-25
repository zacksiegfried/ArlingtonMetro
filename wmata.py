import os

import requests
from dotenv import load_dotenv

load_dotenv()

TRAIN_POSITIONS_URL = "https://api.wmata.com/TrainPositions/TrainPositions?contentType=json"
STANDARD_ROUTES_URL = "https://api.wmata.com/TrainPositions/StandardRoutes?contentType=json"

# Stations ordered west -> east
STATIONS = [
    {"code": "K05", "name": "East Falls Church", "short": "EFC",     "index": 0},
    {"code": "K04", "name": "Ballston",           "short": "Ballston","index": 1},
    {"code": "K03", "name": "Virginia Square",    "short": "VA Sq",   "index": 2},
    {"code": "K02", "name": "Clarendon",          "short": "Clrdn",   "index": 3},
    {"code": "K01", "name": "Courthouse",         "short": "Cthse",   "index": 4},
    {"code": "C05", "name": "Rosslyn",            "short": "Rosslyn", "index": 5},
    {"code": "C04", "name": "Foggy Bottom",       "short": "FggyBt",  "index": 6},
]

STATION_CODES = {s["code"] for s in STATIONS}
STATION_INDEX = {s["code"]: s["index"] for s in STATIONS}
LINE_CODES = {"OR", "SV"}

# Destination codes for direction determination
EASTERN_TERMINALS = {"G05", "D13"}  # Largo Town Center, New Carrollton
WESTERN_TERMINALS = {"K08", "N12"}  # Vienna/Fairfax-GMU, Ashburn

# ---------------------------------------------------------------------------
# Route map — built once at startup by build_route_map()
#
# Structure:
#   route_map[(LineCode, TrackNum)] = {
#       "seq_by_circuit": {CircuitId: SeqNum, ...},   # all circuits on this route
#       "station_seqs":   [SeqNum, ...]                # SeqNums for our 7 stations,
#                                                      # in west->east order
#   }
#
# TrackNum 1 = eastbound (toward Largo/Ashburn)
# TrackNum 2 = westbound (toward Vienna)
# ---------------------------------------------------------------------------
_route_map: dict = {}


def _api_get(url: str) -> dict:
    api_key = os.environ["WMATA_API_KEY"]
    resp = requests.get(url, headers={"api_key": api_key}, timeout=10)
    resp.raise_for_status()
    return resp.json()


def build_route_map() -> None:
    """
    Fetch StandardRoutes once and build the CircuitId->SeqNum lookup tables
    for OR and SV lines. Called at Flask startup.
    """
    global _route_map
    data = _api_get(STANDARD_ROUTES_URL)

    for route in data["StandardRoutes"]:
        line = route["LineCode"]
        track = route["TrackNum"]
        if line not in LINE_CODES:
            continue

        circuits = route["TrackCircuits"]

        # Map every CircuitId to its SeqNum on this route
        seq_by_circuit = {c["CircuitId"]: c["SeqNum"] for c in circuits}

        # Collect SeqNums for our 7 stations, in the order they appear
        station_seqs = []
        for c in circuits:
            if c.get("StationCode") in STATION_CODES:
                station_seqs.append({
                    "code":   c["StationCode"],
                    "seq":    c["SeqNum"],
                    "index":  STATION_INDEX[c["StationCode"]],
                })

        # Sort by SeqNum so order matches direction of travel on this track
        station_seqs.sort(key=lambda s: s["seq"])

        _route_map[(line, track)] = {
            "seq_by_circuit": seq_by_circuit,
            "station_seqs":   station_seqs,
        }


def _get_direction(destination_code: str) -> str | None:
    if destination_code in EASTERN_TERMINALS:
        return "eastbound"
    if destination_code in WESTERN_TERMINALS:
        return "westbound"
    return None


def _track_for_direction(direction: str) -> int:
    # TrackNum 1 = eastbound, TrackNum 2 = westbound
    return 1 if direction == "eastbound" else 2


def fetch_train_positions() -> list[dict]:
    """Fetch live train positions from WMATA."""
    return _api_get(TRAIN_POSITIONS_URL).get("TrainPositions", [])


def parse_trains(raw_trains: list[dict]) -> list[dict]:
    """
    Convert raw TrainPositions entries into positioned train objects
    for our 7-station corridor.

    Position is derived from SeqNum: we find which pair of corridor stations
    the train's SeqNum falls between, then compute fractional progress through
    that segment.

    Returns list of dicts:
        line        "OR" | "SV"
        direction   "eastbound" | "westbound"
        segment     [from_station_index, to_station_index]
        position    0.0 – 1.0 (progress through segment)
        cars        int
        destination str
        status      "normal" | "no_passengers"
    """
    if not _route_map:
        return []

    result = []

    for train in raw_trains:
        line = train.get("LineCode")
        if line not in LINE_CODES:
            continue
        if train.get("ServiceType") not in ("Normal", "NoPassengers"):
            continue

        dest_code = train.get("DestinationStationCode", "")
        direction = _get_direction(dest_code)
        if direction is None:
            continue

        track = _track_for_direction(direction)
        route = _route_map.get((line, track))
        if route is None:
            continue

        circuit_id = train.get("CircuitId")
        train_seq = route["seq_by_circuit"].get(circuit_id)
        if train_seq is None:
            continue

        station_seqs = route["station_seqs"]  # sorted by SeqNum, west->east for track1

        # Find which segment this SeqNum falls in.
        # For track 1 (eastbound): SeqNums increase west->east.
        # For track 2 (westbound): SeqNums increase east->west (reversed corridor).
        # We need to find two adjacent corridor stations that bracket train_seq.

        segment_from = None
        segment_to = None
        seg_seq_from = None
        seg_seq_to = None

        n = len(station_seqs)
        for i in range(n - 1):
            a = station_seqs[i]
            b = station_seqs[i + 1]
            lo = min(a["seq"], b["seq"])
            hi = max(a["seq"], b["seq"])
            if lo <= train_seq <= hi:
                segment_from = a
                segment_to = b
                seg_seq_from = a["seq"]
                seg_seq_to = b["seq"]
                break

        if segment_from is None:
            # Train is outside our corridor
            continue

        # Fractional position: 0.0 = at segment_from station, 1.0 = at segment_to station
        seg_len = abs(seg_seq_to - seg_seq_from)
        if seg_len == 0:
            position = 0.5
        else:
            # For track 1 (eastbound): higher SeqNum = further east = closer to segment_to
            # For track 2 (westbound): higher SeqNum = further west = closer to segment_to
            if seg_seq_to > seg_seq_from:
                position = (train_seq - seg_seq_from) / seg_len
            else:
                position = (seg_seq_from - train_seq) / seg_len

        # Map segment station indices to our west->east corridor indices
        # segment_from/to are ordered by SeqNum on this track, but we always
        # want [from_idx, to_idx] to represent the direction of travel.
        if direction == "eastbound":
            from_idx = segment_from["index"]
            to_idx   = segment_to["index"]
        else:
            # Westbound: train travels from higher-index to lower-index station
            from_idx = segment_to["index"]
            to_idx   = segment_from["index"]

        result.append({
            "line":        line,
            "direction":   direction,
            "segment":     [from_idx, to_idx],
            "position":    round(position, 3),
            "cars":        train.get("CarCount", "?"),
            "destination": dest_code,
            "train_id":    train.get("TrainId", ""),
            "status":      "normal" if train.get("ServiceType") == "Normal" else "no_passengers",
        })

    return result
