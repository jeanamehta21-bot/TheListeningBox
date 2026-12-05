from collections import Counter
from datetime import datetime

from flask import Flask, abort, jsonify, render_template_string, send_file
from pathlib import Path

from config import HOST, PORT, RECORDINGS_DIR
from database import get_connection
from station_health import get_station_health
from database import initialize_database, recent_detections, recent_recordings

app = Flask(__name__)
from research_dashboard import research
app.register_blueprint(research)

HTML = """
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="#f4f1e8">
<title>The Listening Box — Field journal</title>
<style>
:root {
  color-scheme: light;
  --paper: #f4f1e8;
  --surface: #fbfaf6;
  --surface-alt: #eeece2;
  --ink: #202b22;
  --muted: #74796d;
  --line: #d9d8ca;
  --green: #355b43;
  --green-soft: #e5eadf;
  --rust: #a65f3d;
  --gold: #b68a4a;
  --serif: Georgia, "Times New Roman", serif;
  --sans: "Avenir Next", Avenir, "Segoe UI", sans-serif;
}
* { box-sizing: border-box; }
html { scroll-behavior: smooth; }
body { margin: 0; background: var(--paper); color: var(--ink); font: 14px/1.6 var(--sans); }
a { color: inherit; }
.shell { max-width: 1240px; margin: 0 auto; padding: 0 38px 54px; }
.masthead { min-height: 78px; display:flex; align-items:center; justify-content:space-between; gap:20px; border-bottom:1px solid var(--line); }
.brand { display:flex; align-items:baseline; gap:12px; }
.brand-name { font: 600 18px/1 var(--serif); letter-spacing:-.02em; }
.brand-sub { color:var(--muted); font-size:10px; letter-spacing:.13em; text-transform:uppercase; }
.status { display:flex; align-items:center; gap:9px; color:var(--muted); font-size:11px; letter-spacing:.04em; }
.dot { width:7px; height:7px; border-radius:50%; background:#6d896c; }
.intro { display:grid; grid-template-columns:minmax(0,1fr) 230px; gap:44px; align-items:end; padding:56px 0 42px; }
.kicker { color:var(--rust); font-size:10px; font-weight:700; letter-spacing:.17em; text-transform:uppercase; }
h1 { max-width:700px; margin:12px 0 13px; font:400 clamp(38px,5.5vw,66px)/.99 var(--serif); letter-spacing:-.045em; }
.intro-copy { max-width:620px; margin:0; color:#60675c; font-size:14px; line-height:1.8; }
.latest { border-left:1px solid var(--line); padding:5px 0 5px 22px; }
.meta-label,.section-kicker { color:var(--muted); font-size:9px; font-weight:700; letter-spacing:.15em; text-transform:uppercase; }
.latest-time { margin:7px 0 2px; font:400 34px/1 var(--serif); }
.latest-note { color:var(--muted); font-size:11px; overflow-wrap:anywhere; }
.nav { display:flex; flex-wrap:wrap; gap:0; border-top:1px solid var(--line); border-bottom:1px solid var(--line); margin-bottom:44px; }
.nav a { padding:13px 17px 12px 0; margin-right:22px; text-decoration:none; color:var(--muted); font-size:10px; letter-spacing:.07em; text-transform:uppercase; }
.nav a:hover,.nav a:first-child { color:var(--green); }
.section { margin:0 0 44px; }
.section-head { display:flex; justify-content:space-between; align-items:baseline; gap:16px; margin-bottom:17px; padding-bottom:11px; border-bottom:1px solid var(--line); }
.section-head h2 { margin:0; font:400 25px/1.15 var(--serif); letter-spacing:-.025em; }
.section-head p { margin:0; color:var(--muted); font-size:11px; }
.stats { display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); border-top:1px solid var(--line); border-bottom:1px solid var(--line); }
.stat { padding:17px 20px 18px 0; margin-right:20px; border-right:1px solid var(--line); }
.stat:last-child { border:0; margin:0; }
.stat-label { color:var(--muted); font-size:9px; font-weight:700; letter-spacing:.13em; text-transform:uppercase; }
.stat-value { margin-top:5px; font:400 34px/1.1 var(--serif); font-variant-numeric:tabular-nums; }
.stat-note { margin-top:4px; color:var(--muted); font-size:10px; }
.analysis-grid { display:grid; grid-template-columns:1.1fr .9fr; gap:42px; }
.plain-panel { min-width:0; }
.panel-title { margin:0 0 6px; font:400 19px/1.25 var(--serif); }
.panel-caption { margin:0; color:var(--muted); font-size:11px; }
.chart { display:flex; align-items:end; gap:7px; height:150px; padding:22px 0 0; border-bottom:1px solid var(--line); }
.bar-wrap { flex:1; min-width:0; height:100%; display:flex; flex-direction:column; justify-content:end; align-items:center; gap:7px; }
.bar { width:min(100%,24px); min-height:2px; background:var(--green); }
.bar-label { color:var(--muted); font-size:9px; }
.species-list { margin-top:19px; }
.species-row { display:grid; grid-template-columns:minmax(0,1fr) auto; gap:5px 14px; margin-bottom:15px; font-size:12px; }
.species-name { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.species-count { color:var(--muted); font-variant-numeric:tabular-nums; }
.track { grid-column:1/-1; height:3px; background:#e4e2d7; }
.fill { height:100%; background:var(--green); }
.table-wrap { border-top:1px solid var(--line); overflow-x:auto; }
.table-top { display:flex; justify-content:space-between; align-items:center; gap:16px; padding:0 0 13px; }
.table-top h3 { margin:0; font:400 19px var(--serif); }
.search { width:220px; max-width:48%; border:0; border-bottom:1px solid #b9b9aa; border-radius:0; padding:7px 2px; background:transparent; color:var(--ink); font:12px var(--sans); outline-offset:3px; }
table { width:100%; border-collapse:collapse; min-width:680px; }
th,td { padding:12px 13px 12px 0; text-align:left; border-bottom:1px solid #e3e1d7; font-size:11px; vertical-align:middle; }
th { color:var(--muted); font-size:9px; font-weight:700; letter-spacing:.12em; text-transform:uppercase; }
td strong { font-weight:650; }
.pill { color:var(--green); font-size:9px; font-weight:700; letter-spacing:.08em; text-transform:uppercase; }
.muted { color:var(--muted); }
audio.recording-player { width:175px; height:30px; vertical-align:middle; }
.empty { padding:23px 0; color:var(--muted); font:italic 15px var(--serif); }
.note { margin-top:22px; padding:14px 0; border-top:1px solid var(--line); border-bottom:1px solid var(--line); color:var(--muted); font-size:10px; line-height:1.8; }
.note strong { color:var(--ink); font-weight:650; }
.footer { padding-top:24px; color:var(--muted); font-size:9px; letter-spacing:.12em; text-transform:uppercase; }
@media(max-width:760px) {
 .shell { padding:0 20px 38px; }
 .intro { grid-template-columns:1fr; gap:24px; padding:40px 0 30px; }
 .latest { border-left:0; border-top:1px solid var(--line); padding:14px 0 0; }
 .analysis-grid { grid-template-columns:1fr; gap:30px; }
 .stats { grid-template-columns:repeat(2,minmax(0,1fr)); }
 .stat:nth-child(2) { border-right:0; }
 .stat:nth-child(3),.stat:nth-child(4) { border-top:1px solid var(--line); }
 .nav { margin-bottom:32px; }
 .nav a { margin-right:15px; padding:11px 0; }
}
@media(max-width:440px) {
 .shell { padding-left:15px; padding-right:15px; }
 .masthead { align-items:flex-start; flex-direction:column; justify-content:center; padding:16px 0; gap:9px; }
 .brand { flex-wrap:wrap; }
 .section-head { align-items:flex-start; flex-direction:column; gap:4px; }
 .stat-value { font-size:29px; }
}
</style>
</head>
<body>
<main class="shell">
  <header class="masthead">
    <div class="brand">
      <div class="brand-name">The Listening Box</div>
      <div class="brand-sub">Field journal · Acoustic biodiversity</div>
    </div>
    <div class="status"><span class="dot" style="background: {{ '#6d896c' if station_health.status == 'healthy' else '#bd8a45' if station_health.status == 'attention' else '#a75d4a' }}"></span>{{ 'Station online' if station_health.status == 'healthy' else 'Station needs attention' if station_health.status == 'attention' else 'Station offline' }}</div>
  </header>

  <section class="intro">
    <div>
      <div class="kicker">Listening site · Observation log</div>
      <h1>A closer listen to the living world.</h1>
      <p class="intro-copy">A record of the soundscape around the monitoring site. Explore saved recordings, examine patterns in candidate bird and wildlife sounds, and keep track of the station itself.</p>
    </div>
    <aside class="latest">
      <div class="meta-label">Most recent recording</div>
      <div class="latest-time">{{ latest_recording }}</div>
      <div class="latest-note">{{ latest_recording_note }}</div>
      <div class="latest-note" style="margin-top:9px">Scheduler {{ 'running' if station_health.scheduler_active else 'not running' }} · {{ 'audio file saved' if station_health.latest_recording_exists else 'audio file missing' }}{% if station_health.disk_free_gb is not none %} · {{ station_health.disk_free_gb }} GB free{% endif %}</div>
    </aside>
  </section>

  <nav class="nav" aria-label="Dashboard sections">
    <a href="#overview">Overview</a><a href="#activity">Activity</a><a href="#detections">Detections</a><a href="#recordings">Recordings</a><a href="/timeline">Timeline</a><a href="/species">Species</a><a href="/review">Review</a><a href="/weather">Weather</a><a href="/health">Station</a>
  </nav>

  <section class="section" id="overview">
    <div class="section-head"><h2>At a glance</h2><p>Recent saved activity · not lifetime totals</p></div>
    <div class="stats">
      <div class="stat"><div class="stat-label">Candidate detections</div><div class="stat-value">{{ detections|length }}</div><div class="stat-note">Latest 100 database entries</div></div>
      <div class="stat"><div class="stat-label">Recordings</div><div class="stat-value">{{ recordings|length }}</div><div class="stat-note">Latest 30 saved audio files</div></div>
      <div class="stat"><div class="stat-label">Candidate labels</div><div class="stat-value">{{ species_count }}</div><div class="stat-note">Distinct labels in recent detections</div></div>
      <div class="stat"><div class="stat-label">Average model score</div><div class="stat-value">{{ average_confidence }}</div><div class="stat-note">Recent scores, when available</div></div>
    </div>
  </section>

  <section class="section" id="activity">
    <div class="section-head"><h2>Patterns in the recordings</h2><p>Based on saved candidate detections</p></div>
    <div class="analysis-grid">
      <div class="plain-panel">
        <h3 class="panel-title">Activity by hour</h3><p class="panel-caption">Distribution of recent detections by timestamp</p>
        {% if hourly_values %}
        <div class="chart" role="img" aria-label="Bar chart showing recent detections by hour">
          {% for hour, count, height in hourly_values %}
          <div class="bar-wrap" title="{{ hour }}:00 — {{ count }} detections"><div class="bar" style="height:{{ height }}%"></div><div class="bar-label">{{ hour }}</div></div>
          {% endfor %}
        </div>
        {% else %}<div class="empty">Hourly activity will appear when detections are available.</div>{% endif %}
      </div>
      <div class="plain-panel">
        <h3 class="panel-title">Most frequent candidate labels</h3><p class="panel-caption">Counts from the latest saved detections</p>
        {% if top_species %}
        <div class="species-list">{% for name, count, width in top_species %}
          <div class="species-row"><div class="species-name">{{ name }}</div><div class="species-count">{{ count }}</div><div class="track"><div class="fill" style="width:{{ width }}%"></div></div></div>
        {% endfor %}</div>
        {% else %}<div class="empty">No candidate labels have been saved yet.</div>{% endif %}
      </div>
    </div>
  </section>

  <section class="section" id="detections">
    <div class="section-head"><h2>Detection record</h2><p>Model outputs are candidates, not confirmed observations</p></div>
    <div class="table-top"><h3>Recent sound detections</h3><input class="search" id="detectionSearch" type="search" placeholder="Filter this table" aria-label="Filter detections"></div>
    {% if detections %}
    <div class="table-wrap"><table id="detectionTable">
      <thead><tr><th>Model</th><th>Group</th><th>Candidate label</th><th>Scientific name</th><th>Score</th><th>Time</th></tr></thead>
      <tbody>{% for d in detections %}<tr>
        <td>{{ d.model_name }}</td><td><span class="pill">{{ d.category }}</span></td><td><strong>{{ d.species }}</strong></td><td class="muted">{{ d.scientific_name if d.scientific_name else "—" }}</td>
        <td>{% if d.confidence is not none %}{{ "%.1f"|format(d.confidence * 100) }}%{% else %}—{% endif %}</td><td>{{ d.created_at }}</td>
      </tr>{% endfor %}</tbody>
    </table></div>
    {% else %}<div class="empty">No detections have been saved. Recording can still be active while classification is disabled.</div>{% endif %}
  </section>

  <section class="section" id="recordings">
    <div class="section-head"><h2>Recording archive</h2><p>Listen to the source audio and inspect its measurements</p></div>
    {% if recordings %}
    <div class="table-wrap"><table>
      <thead><tr><th>Recorded at</th><th>Listen</th><th>Length</th><th>File size</th><th>Relative level</th><th>RMS</th><th>Peak</th><th>Pi temperature</th></tr></thead>
      <tbody>{% for r in recordings %}<tr>
        <td>{{ r.started_at }}</td><td><audio class="recording-player" controls preload="none" src="{{ url_for('recording_audio', recording_id=r.id) }}">Audio playback is not supported by this browser.</audio></td>
        <td>{{ r.duration_seconds if r.duration_seconds is not none else "—" }} s</td><td>{{ r.size_bytes if r.size_bytes is not none else "—" }}</td><td>{{ r.sound_level if r.sound_level else "—" }}</td>
        <td>{{ r.audio_rms if r.audio_rms is not none else "—" }}</td><td>{{ r.audio_peak if r.audio_peak is not none else "—" }}</td><td>{{ r.cpu_temperature_c if r.cpu_temperature_c is not none else "—" }}{% if r.cpu_temperature_c is not none %} °C{% endif %}</td>
      </tr>{% endfor %}</tbody>
    </table></div>
    {% else %}<div class="empty">No recordings have been saved yet.</div>{% endif %}
  </section>

  <div class="note"><strong>Interpreting the measurements.</strong> A model confidence score is not a verified probability. RMS and peak are digital audio measurements, not calibrated decibels. CPU temperature is the Raspberry Pi temperature, not outdoor air temperature. The microphone does not determine GPS coordinates.</div>
  <footer class="footer">The Listening Box · Local-first acoustic biodiversity monitoring</footer>
</main>
<script>
(() => {
  const search = document.getElementById("detectionSearch");
  const table = document.getElementById("detectionTable");
  if (!search || !table) return;
  search.addEventListener("input", () => {
    const term = search.value.toLowerCase().trim();
    table.querySelectorAll("tbody tr").forEach(row => { row.hidden = !row.textContent.toLowerCase().includes(term); });
  });
})();
</script>
</body>
</html>
"""

def _dashboard_context():
    detections = recent_detections()
    recordings = recent_recordings()
    labels = Counter((d.get("species") or "Unknown") for d in detections)
    top_count = max(labels.values(), default=1)
    top_species = [(name, count, round(count / top_count * 100)) for name, count in labels.most_common(6)]
    hourly = Counter()
    for detection in detections:
        timestamp = detection.get("created_at") or ""
        try:
            hour = datetime.fromisoformat(timestamp).hour
        except (TypeError, ValueError):
            continue
        hourly[hour] += 1
    max_hourly = max(hourly.values(), default=1)
    hourly_values = [(hour, hourly[hour], max(4, round(hourly[hour] / max_hourly * 100))) for hour in range(24)] if hourly else []
    confidences = [float(d["confidence"]) for d in detections if d.get("confidence") is not None]
    average_confidence = f"{sum(confidences) / len(confidences) * 100:.1f}%" if confidences else "—"
    latest = recordings[0].get("started_at") if recordings else None
    if latest:
        latest_recording = latest[11:16] if len(latest) >= 16 else latest
        latest_recording_note = latest
    else:
        latest_recording = "—"
        latest_recording_note = "No saved recordings yet"
    station_health = get_station_health()
    return {
        "station_health": station_health, "detections": detections, "recordings": recordings,
        "species_count": len(labels), "average_confidence": average_confidence,
        "top_species": top_species, "hourly_values": hourly_values,
        "latest_recording": latest_recording, "latest_recording_note": latest_recording_note,
    }

@app.route("/")
def index():
    return render_template_string(HTML, **_dashboard_context())

@app.route("/recordings/<int:recording_id>/audio")
def recording_audio(recording_id):
    with get_connection() as conn:
        row = conn.execute("SELECT file_path FROM recordings WHERE id = ?", (recording_id,)).fetchone()
    if row is None:
        abort(404)
    audio_path = Path(row["file_path"]).resolve()
    recordings_root = RECORDINGS_DIR.resolve()
    if not audio_path.is_relative_to(recordings_root) or not audio_path.is_file():
        abort(404)
    return send_file(audio_path, mimetype="audio/wav", as_attachment=False, conditional=True)

@app.route("/api/station-health")
def api_station_health():
    return jsonify(get_station_health())

@app.route("/api/detections")
def api_detections():
    return jsonify(recent_detections())

@app.route("/api/recordings")
def api_recordings():
    return jsonify(recent_recordings())

if __name__ == "__main__":
    initialize_database()
    app.run(host=HOST, port=PORT, debug=False)
