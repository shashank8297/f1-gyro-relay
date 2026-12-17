import os
from aiohttp import web

pc_ws = None
phone_ws = None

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
    display: flex; justify-content: space-between; align-items: center;
    padding: 6px 12px; background: #1c1c1c; border-radius: 8px; font-size: 13px;
  }
  .top-bar button {
    padding: 6px 10px; border: none; border-radius: 6px;
    background: #e10600; color: #fff; font-weight: bold; font-size: 12px;
  }
  .top-bar button.secondary { background: #333; margin-left: 4px; }
  .top-bar button.active-toggle { background: #0070f3; }
  #steerReadout { font-size: 16px; font-weight: bold; color: #ffd400; }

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

  /* Pressure-sensitive vertical slider track */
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
    <div>
      <button id="gyroBtn">Start Gyro</button>
      <button id="calBtn" class="secondary">Zero</button>
      <button id="holdBtn" class="secondary">Snap: ON</button>
    </div>
  </div>

  <div class="grid">
    <!-- Left Side: G-UP over Pressure BRAKE -->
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

    <!-- Center Strip: Essential F1 Buttons -->
    <div class="center-col">
      <div id="drsBtn" class="btn mid-btn">DRS<br>(Y)</div>
      <div id="ersBtn" class="btn mid-btn">OVERTAKE<br>(B)</div>
      <div id="pitBtn" class="btn mid-btn">PIT LIMIT<br>(LB)</div>
      <div id="mfdBtn" class="btn mid-btn">MFD / CAM<br>(RB)</div>
      <div id="pauseBtn" class="btn mid-btn">PAUSE</div>
    </div>

    <!-- Right Side: G-DO over Pressure GAS -->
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
let ws = null;
let zeroOffset = 0;
let currentBeta = 0;
let gyroRunning = false;
let snapToZeroOnRelease = true;

const state = {
  steer: 0, rt: 0, lt: 0,
  a: 0, b: 0, x: 0, y: 0,
  lb: 0, rb: 0, start: 0
};

function connect() {
  const proto = location.protocol === 'https:' ? 'wss://' : 'ws://';
  ws = new WebSocket(proto + location.host + '/ws?role=phone');
  ws.onopen = () => statusEl.textContent = 'Connected';
  ws.onclose = () => { statusEl.textContent = 'Reconnecting...'; setTimeout(connect, 1500); };
}
connect();

function tiltToSteer(deg, maxAngle = 35, deadzone = 3) {
  if (Math.abs(deg) < deadzone) return 0;
  const adjusted = Math.sign(deg) * (Math.abs(deg) - deadzone);
  return Math.max(-1, Math.min(1, adjusted / (maxAngle - deadzone)));
}

function handleOrientation(e) {
  if (e.beta === null) return;
  currentBeta = e.beta;
  const rawDeg = currentBeta - zeroOffset;
  state.steer = Number(tiltToSteer(rawDeg).toFixed(3));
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
  const on = (e) => { e.preventDefault(); state[key] = 1; el.classList.add('active'); };
  const off = (e) => { e.preventDefault(); state[key] = 0; el.classList.remove('active'); };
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
  }
}, 16);
</script>
</body>
</html>
"""

async def index(request):
    return web.Response(text=HTML_PAGE, content_type='text/html')

async def ws_handler(request):
    global pc_ws, phone_ws
    role = request.query.get('role', 'phone')
    ws = web.WebSocketResponse()
    await ws.prepare(request)

    if role == 'pc':
        pc_ws = ws
        print("AntCloud PC connected")
    else:
        phone_ws = ws
        print("Phone connected")

    try:
        async for msg in ws:
            if msg.type == web.WSMsgType.TEXT:
                if role == 'phone' and pc_ws and not pc_ws.closed:
                    await pc_ws.send_str(msg.data)
    finally:
        if role == 'pc' and pc_ws is ws:
            pc_ws = None
            print("AntCloud PC disconnected")
        elif role == 'phone' and phone_ws is ws:
            phone_ws = None
            print("Phone disconnected")
    return ws

app = web.Application()
app.router.add_get('/', index)
app.router.add_get('/ws', ws_handler)

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 8080))
    web.run_app(app, host='0.0.0.0', port=port)
