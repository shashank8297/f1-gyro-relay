import os
import sys
import time
import logging
from aiohttp import web

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    stream=sys.stdout,
    force=True,
)
log = logging.getLogger("f1-relay")

pc_clients = set()
phone_clients = set()
phone_pkt_count = 0
pc_fwd_count = 0
last_log_time = 0.0

HTML_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0, user-scalable=no" />
<title>F1 Gyro Wheel</title>
<style>
  * { box-sizing: border-box; user-select: none; -webkit-user-select: none; touch-action: none; }
  body {
    margin: 0; height: 100vh; width: 100vw; overflow: hidden;
    background: #111; color: #fff; font-family: system-ui, sans-serif;
    display: flex; flex-direction: column; padding: 10px; gap: 10px;
  }
  .top-bar {
    display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center;
    padding: 6px 10px; background: #1c1c1c; border-radius: 8px; font-size: 12px; gap: 8px;
  }
  .top-bar button {
    padding: 5px 9px; border: none; border-radius: 6px;
    background: #e10600; color: #fff; font-weight: bold; font-size: 12px;
  }
  .top-bar button.secondary { background: #333; }
  .top-bar button.active-toggle { background: #0070f3; }
  .sens-box {
    display: flex; align-items: center; gap: 6px;
    background: #252525; padding: 3px 8px; border-radius: 6px;
  }
  .sens-box input[type="range"] {
    width: 85px; accent-color: #ffd400;
  }
  #steerReadout { font-size: 15px; font-weight: bold; color: #ffd400; min-width: 48px; text-align: center; }

  .grid {
    flex: 1; display: flex; justify-content: space-between; gap: 12px;
  }
  .col {
    flex: 1; display: flex; flex-direction: column; gap: 10px;
  }
  .center-col {
    width: 118px; display: flex; flex-direction: column; justify-content: space-between; gap: 8px;
  }
  .btn {
    border: 2px solid #000; border-radius: 10px;
    display: flex; justify-content: center; align-items: center;
    font-weight: 900; letter-spacing: 0.5px; color: #fff;
    text-shadow: 0 2px 4px rgba(0,0,0,0.6); text-align: center;
  }
  .gear {
    height: 24%; font-size: 22px;
  }
  #gUp { background: #4da86f; }
  #gUp.active { background: #7dffab; color: #000; }
  #gDown { background: #8f3b28; }
  #gDown.active { background: #d95a3e; }

  .mid-btn {
    flex: 1; font-size: 13px; background: #262626;
  }
  .mid-btn.active { background: #ffd400; color: #000; }
  #drsBtn { background: #0a58ca; }
  #drsBtn.active { background: #3d8bfd; }
  #ersBtn { background: #b45309; }
  #ersBtn.active { background: #f59e0b; color: #000; }
  #pitBtn { background: #6b21a8; }
  #pitBtn.active { background: #a855f7; }

  .slider-track {
    position: relative; flex: 1; overflow: hidden;
    border: 3px solid #000; border-radius: 12px;
    display: flex; justify-content: center; align-items: center;
  }
  #brakeTrack { background: #2a0c0e; }
  #gasTrack { background: #0b2912; }

  .slider-fill {
    position: absolute; left: 0; right: 0; bottom: 0;
    height: 0%; pointer-events: none; transition: height 0.02s linear;
  }
  #brakeFill { background: #e01b24; }
  #gasFill { background: #19a33c; }

  .slider-label {
    position: relative; z-index: 2; text-align: center;
    pointer-events: none; font-weight: 900;
    text-shadow: 0 2px 6px rgba(0,0,0,0.85);
  }
  .slider-title { font-size: 28px; display: block; }
  .slider-pct { font-size: 20px; color: #fff275; margin-top: 4px; display: block; }
</style>
</head>
<body>
  <div class="top-bar">
    <span id="status">Disconnected</span>
    <span id="steerReadout">0%</span>

    <div class="sens-box">
      <button id="sensDown" class="secondary">-</button>
      <span>Sens: <strong id="sensVal">1.0x</strong></span>
      <input id="sensSlider" type="range" min="0.5" max="2.2" step="0.1" value="1.0" />
      <button id="sensUp" class="secondary">+</button>
    </div>

    <div style="display:flex; gap:5px;">
      <button id="gyroBtn">Start Gyro</button>
      <button id="calBtn" class="secondary">Zero</button>
      <button id="holdBtn" class="secondary">Snap: ON</button>
    </div>
  </div>

  <div class="grid">
    <div class="col">
      <div id="gUp" class="btn gear">G-UP</div>
      <div id="brakeTrack" class="slider-track">
        <div id="brakeFill" class="slider-fill"></div>
        <div class="slider-label">
          <span class="slider-title">BRAKE</span>
          <span id="brakePct" class="slider-pct">0%</span>
        </div>
      </div>
    </div>

    <div class="center-col">
      <div id="drsBtn" class="btn mid-btn">DRS<br>(Y)</div>
      <div id="ersBtn" class="btn mid-btn">OVERTAKE<br>(B)</div>
      <div id="pitBtn" class="btn mid-btn">PIT LIMIT<br>(LB)</div>
      <div id="mfdBtn" class="btn mid-btn">MFD / CAM<br>(RB)</div>
      <div id="pauseBtn" class="btn mid-btn">PAUSE</div>
    </div>

    <div class="col">
      <div id="gDown" class="btn gear">G-DO</div>
      <div id="gasTrack" class="slider-track">
        <div id="gasFill" class="slider-fill"></div>
        <div class="slider-label">
          <span class="slider-title">GAS</span>
          <span id="gasPct" class="slider-pct">0%</span>
        </div>
      </div>
    </div>
  </div>

<script>
const statusEl = document.getElementById('status');
const readoutEl = document.getElementById('steerReadout');
const holdBtn = document.getElementById('holdBtn');
const sensSlider = document.getElementById('sensSlider');
const sensValEl = document.getElementById('sensVal');

let ws = null;
let zeroOffset = 0;
let currentBeta = 0;
let gyroRunning = false;
let snapToZeroOnRelease = true;
let sensitivity = 1.0;
const baseMaxAngle = 35;
let lastVib = 0;
let sentCount = 0;

const state = {
  steer: 0, rt: 0, lt: 0,
  a: 0, b: 0, x: 0, y: 0,
  lb: 0, rb: 0, start: 0
};

function renderStatus(label) {
  statusEl.textContent = `${label} (${sentCount})`;
}

function connect() {
  const proto = location.protocol === 'https:' ? 'wss://' : 'ws://';
  const url = proto + location.host + '/ws?role=phone';
  renderStatus('Connecting');
  ws = new WebSocket(url);
  ws.onopen = () => renderStatus('Connected');
  ws.onerror = () => renderStatus('WS Error');
  ws.onclose = (ev) => {
    renderStatus(`Closed:${ev.code}`);
    setTimeout(connect, 1500);
  };
  ws.onmessage = (event) => {
    try {
      const data = JSON.parse(event.data);
      if (typeof data.vib !== 'undefined' && navigator.vibrate) {
        const now = Date.now();
        if (data.vib > 0.08 && now - lastVib > 70) {
          const ms = Math.round(25 + data.vib * 75);
          navigator.vibrate(ms);
          lastVib = now;
        }
      }
    } catch (err) {}
  };
}
connect();

function computeSteerFromCurrent() {
  const rawDeg = currentBeta - zeroOffset;
  const effectiveMaxAngle = Math.max(12, baseMaxAngle / sensitivity);
  const deadzone = 3;
  if (Math.abs(rawDeg) < deadzone) return 0;
  const adjusted = Math.sign(rawDeg) * (Math.abs(rawDeg) - deadzone);
  return Math.max(-1, Math.min(1, adjusted / (effectiveMaxAngle - deadzone)));
}

function setSensitivity(val) {
  sensitivity = Number(Math.max(0.5, Math.min(2.2, val)).toFixed(1));
  sensSlider.value = sensitivity;
  sensValEl.textContent = sensitivity.toFixed(1) + 'x';
  if (gyroRunning) {
    state.steer = Number(computeSteerFromCurrent().toFixed(3));
    readoutEl.textContent = Math.round(state.steer * 100) + '%';
  }
}

sensSlider.addEventListener('input', (e) => setSensitivity(parseFloat(e.target.value)));
document.getElementById('sensDown').addEventListener('click', () => setSensitivity(sensitivity - 0.1));
document.getElementById('sensUp').addEventListener('click', () => setSensitivity(sensitivity + 0.1));

function handleOrientation(e) {
  if (e.beta === null) return;
  currentBeta = e.beta;
  state.steer = Number(computeSteerFromCurrent().toFixed(3));
  readoutEl.textContent = Math.round(state.steer * 100) + '%';
}

document.getElementById('gyroBtn').addEventListener('click', () => {
  if (gyroRunning) return;
  gyroRunning = true;
  if (typeof DeviceOrientationEvent !== 'undefined' && typeof DeviceOrientationEvent.requestPermission === 'function') {
    DeviceOrientationEvent.requestPermission().then(res => {
      if (res === 'granted') window.addEventListener('deviceorientation', handleOrientation);
    });
  } else {
    window.addEventListener('deviceorientation', handleOrientation);
  }
  document.getElementById('gyroBtn').textContent = 'Gyro ON';
});

document.getElementById('calBtn').addEventListener('click', () => {
  zeroOffset = currentBeta;
});

holdBtn.addEventListener('click', () => {
  snapToZeroOnRelease = !snapToZeroOnRelease;
  holdBtn.textContent = snapToZeroOnRelease ? 'Snap: ON' : 'Snap: OFF';
  holdBtn.classList.toggle('active-toggle', !snapToZeroOnRelease);
});

function bindTouch(id, key) {
  const el = document.getElementById(id);
  const on = (e) => {
    e.preventDefault();
    state[key] = 1;
    el.classList.add('active');
    if (navigator.vibrate) navigator.vibrate(15);
  };
  const off = (e) => {
    e.preventDefault();
    state[key] = 0;
    el.classList.remove('active');
  };
  el.addEventListener('touchstart', on);
  el.addEventListener('touchend', off);
  el.addEventListener('touchcancel', off);
  el.addEventListener('mousedown', on);
  el.addEventListener('mouseup', off);
  el.addEventListener('mouseleave', off);
}

bindTouch('gUp', 'a');
bindTouch('gDown', 'x');
bindTouch('drsBtn', 'y');
bindTouch('ersBtn', 'b');
bindTouch('pitBtn', 'lb');
bindTouch('mfdBtn', 'rb');
bindTouch('pauseBtn', 'start');

function bindVerticalSlider(trackId, fillId, pctId, stateKey) {
  const track = document.getElementById(trackId);
  const fill = document.getElementById(fillId);
  const pctEl = document.getElementById(pctId);
  let active = false;

  function updateFromClientY(clientY) {
    const rect = track.getBoundingClientRect();
    const ratio = (rect.bottom - clientY) / rect.height;
    const clamped = Math.max(0, Math.min(1, ratio));
    const rounded = Number(clamped.toFixed(2));
    state[stateKey] = rounded;
    fill.style.height = (rounded * 100) + '%';
    pctEl.textContent = Math.round(rounded * 100) + '%';
  }

  function resetSlider() {
    if (!snapToZeroOnRelease) return;
    state[stateKey] = 0;
    fill.style.height = '0%';
    pctEl.textContent = '0%';
  }

  track.addEventListener('touchstart', (e) => {
    e.preventDefault();
    active = true;
    updateFromClientY(e.touches[0].clientY);
  });
  track.addEventListener('touchmove', (e) => {
    e.preventDefault();
    if (!active) return;
    updateFromClientY(e.touches[0].clientY);
  });
  track.addEventListener('touchend', (e) => {
    e.preventDefault();
    active = false;
    resetSlider();
  });
  track.addEventListener('touchcancel', (e) => {
    e.preventDefault();
    active = false;
    resetSlider();
  });
  track.addEventListener('mousedown', (e) => {
    active = true;
    updateFromClientY(e.clientY);
  });
  window.addEventListener('mousemove', (e) => {
    if (!active) return;
    updateFromClientY(e.clientY);
  });
  window.addEventListener('mouseup', () => {
    if (!active) return;
    active = false;
    resetSlider();
  });
}

bindVerticalSlider('brakeTrack', 'brakeFill', 'brakePct', 'lt');
bindVerticalSlider('gasTrack', 'gasFill', 'gasPct', 'rt');

setInterval(() => {
  if (ws && ws.readyState === WebSocket.OPEN) {
    ws.send(JSON.stringify(state));
    sentCount += 1;
    if (sentCount % 30 === 0) {
      renderStatus('Connected');
    }
  }
}, 16);
</script>
</body>
</html>
"""

async def index(request):
    log.info("GET / from %s", request.remote)
    return web.Response(text=HTML_PAGE, content_type='text/html')

async def ws_handler(request):
    global phone_pkt_count, pc_fwd_count, last_log_time
    role = request.query.get('role', 'phone')
    ws = web.WebSocketResponse(heartbeat=25.0)
    await ws.prepare(request)

    if role == 'pc':
        pc_clients.add(ws)
        log.info("PC WebSocket connected (remote=%s, total_pc=%d)", request.remote, len(pc_clients))
    else:
        phone_clients.add(ws)
        log.info("PHONE WebSocket connected (remote=%s, total_phone=%d)", request.remote, len(phone_clients))

    try:
        async for msg in ws:
            if msg.type == web.WSMsgType.TEXT:
                if role == 'phone':
                    phone_pkt_count += 1
                    now = time.monotonic()
                    live_pcs = [c for c in list(pc_clients) if not c.closed]
                    pc_ready = len(live_pcs) > 0
                    sent_this_pkt = 0
                    for client in live_pcs:
                        try:
                            await client.send_str(msg.data)
                            pc_fwd_count += 1
                            sent_this_pkt += 1
                        except Exception as send_exc:
                            log.warning("Removing dead PC socket: %s", send_exc)
                            pc_clients.discard(client)
                    if now - last_log_time >= 2.0 or phone_pkt_count <= 5:
                        last_log_time = now
                        log.info(
                            "PHONE rx#%d pc_ready=%s sent=%d fwd#%d payload=%s",
                            phone_pkt_count, pc_ready, sent_this_pkt, pc_fwd_count, msg.data
                        )
                elif role == 'pc':
                    for pclient in [p for p in list(phone_clients) if not p.closed]:
                        try:
                            await pclient.send_str(msg.data)
                        except Exception:
                            phone_clients.discard(pclient)
                    log.info("PC->PHONE rumble forwarded: %s", msg.data)
            elif msg.type in (web.WSMsgType.ERROR, web.WSMsgType.CLOSE):
                log.warning("WS non-text frame role=%s type=%s err=%s", role, msg.type, ws.exception())
    except Exception as exc:
        log.exception("WS loop error for role=%s: %s", role, exc)
    finally:
        if role == 'pc':
            pc_clients.discard(ws)
            log.info("PC WebSocket disconnected (remaining_pc=%d)", len(pc_clients))
        else:
            phone_clients.discard(ws)
            log.info("PHONE WebSocket disconnected (remaining_phone=%d, total_rx=%d)", len(phone_clients), phone_pkt_count)
    return ws

app = web.Application()
app.router.add_get('/', index)
app.router.add_get('/ws', ws_handler)

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 8080))
    log.info("Starting relay_server on 0.0.0.0:%d", port)
    web.run_app(app, host='0.0.0.0', port=port)
