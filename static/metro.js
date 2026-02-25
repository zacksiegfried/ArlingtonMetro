// ── Constants ──────────────────────────────────────────────────────────────
// x positions matching SVG viewBox 0 0 900 240, 7 stations evenly spread
const STATION_X = [60, 195, 330, 465, 600, 715, 840];

const TRACK_Y = { eastbound: 75, westbound: 105 };  // y for each directional track
const STATION_Y_TOP    = 68;   // top of station tick
const STATION_Y_BOTTOM = 112;  // bottom of station tick
const STATION_Y_MID    = 90;   // midpoint between tracks for dot

const POLL_MS = 15_000;

// ── SVG helper ─────────────────────────────────────────────────────────────
function svgEl(tag, attrs = {}, text = null) {
    const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
    for (const [k, v] of Object.entries(attrs)) {
        el.setAttribute(k, v);
    }
    if (text !== null) el.textContent = text;
    return el;
}

// ── Draw stations (runs once after first successful API call) ──────────────
let stationsDrawn = false;

function drawStations(stations) {
    const layer = document.getElementById("stations-layer");
    layer.innerHTML = "";

    stations.forEach((s, i) => {
        const x = STATION_X[i];

        // Vertical tick spanning both tracks
        layer.appendChild(svgEl("line", {
            x1: x, y1: STATION_Y_TOP, x2: x, y2: STATION_Y_BOTTOM,
            stroke: "#bbb", "stroke-width": 1.5
        }));

        // Dot between the two tracks — white fill, black border (WMATA style)
        layer.appendChild(svgEl("circle", {
            cx: x, cy: STATION_Y_MID, r: 8,
            class: "station-dot"
        }));

        // Full station name below — wrap on space into two lines
        const words = s.name.split(" ");
        const mid = Math.ceil(words.length / 2);
        const line1 = words.slice(0, mid).join(" ");
        const line2 = words.slice(mid).join(" ");

        const nameText = svgEl("text", { x: x, y: 128, class: "station-label" });
        nameText.appendChild(svgEl("tspan", { x: x, dy: "0" }, line1));
        if (line2) nameText.appendChild(svgEl("tspan", { x: x, dy: "14" }, line2));
        layer.appendChild(nameText);

        // WMATA code above
        layer.appendChild(svgEl("text", {
            x: x, y: 55,
            class: "station-code"
        }, s.code));
    });
}

// ── Draw trains (redrawn on every poll cycle) ──────────────────────────────
function drawTrains(trains) {
    const layer = document.getElementById("trains-layer");
    layer.innerHTML = "";

    trains.forEach(train => {
        const [fromIdx, toIdx] = train.segment;
        const x1 = STATION_X[fromIdx];
        const x2 = STATION_X[toIdx];

        // Interpolate x within the segment
        const x = x1 + (x2 - x1) * train.position;

        const y = TRACK_Y[train.direction];

        const g = svgEl("g", { transform: `translate(${x.toFixed(1)}, ${y})` });

        // Pulse ring for arriving trains
        if (train.status === "normal" && train.position > 0.85) {
            const ringColor = train.line === "OR" ? "#E87722" : "#9EA3A8";
            g.appendChild(svgEl("circle", {
                cx: 0, cy: 0, r: 12,
                class: "pulse-ring",
                stroke: ringColor
            }));
        }

        // ── Front-of-car shape ──
        // The car always faces its direction of travel.
        // We draw it facing right (eastbound), then flip with scaleX(-1) for westbound.
        const flip = train.direction === "westbound" ? "scale(-1,1)" : "";
        const car = svgEl("g", { transform: flip });

        // Body — rounded rectangle
        car.appendChild(svgEl("rect", {
            x: -14, y: -10, width: 28, height: 20, rx: 3,
            class: `train-${train.line}`
        }));

        // Cab nose — rounded front on the right side
        car.appendChild(svgEl("rect", {
            x: 10, y: -10, width: 8, height: 20, rx: 4,
            class: `train-${train.line}`
        }));

        // Left window
        car.appendChild(svgEl("rect", {
            x: -11, y: -7, width: 9, height: 8, rx: 1,
            class: "train-window"
        }));

        // Right window (cab side)
        car.appendChild(svgEl("rect", {
            x: 0, y: -7, width: 9, height: 8, rx: 1,
            class: "train-window"
        }));

        // Headlight — small circle on the nose
        car.appendChild(svgEl("circle", {
            cx: 16, cy: 0, r: 2.5,
            fill: "rgba(255,255,255,0.8)"
        }));

        g.appendChild(car);

        // Tooltip
        const lineName = train.line === "OR" ? "Orange" : "Silver";
        const title = svgEl("title");
        title.textContent =
            `${lineName} Line → ${train.destination} | ${train.cars} cars | Train ${train.train_id}`;
        g.appendChild(title);

        layer.appendChild(g);
    });
}

// ── Polling loop ───────────────────────────────────────────────────────────
async function poll() {
    const statusEl = document.getElementById("status-text");
    try {
        const resp = await fetch("/api/trains");
        if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
        const data = await resp.json();

        if (data.status === "error") {
            throw new Error(data.message || "Unknown server error");
        }

        if (!stationsDrawn && Array.isArray(data.stations) && data.stations.length) {
            drawStations(data.stations);
            stationsDrawn = true;
        }

        drawTrains(data.trains || []);

        const count = (data.trains || []).length;
        const now = new Date().toLocaleTimeString();
        document.getElementById("last-updated").textContent = `Updated: ${now}`;
        statusEl.textContent = count
            ? `${count} train${count !== 1 ? "s" : ""} in corridor`
            : "No trains in corridor";
        statusEl.className = "ok";

    } catch (err) {
        console.error("Poll error:", err);
        statusEl.textContent = `Error: ${err.message}`;
        statusEl.className = "error";
    }
}

poll();
setInterval(poll, POLL_MS);
