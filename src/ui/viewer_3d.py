"""Embed the offline Three.js rig and replay one telemetry session."""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from src.gait.unity_bridge import build_unity_payload

ASSETS = Path(__file__).resolve().parent / "components"


def render_exo_3d(telemetry: pd.DataFrame) -> None:
    """Display a local rig driven by the selected session's calculated frames."""
    st.markdown("### 3D session replay")
    st.caption("Robot actuator angles · simulated rig · drag to rotate and scroll to zoom")
    if telemetry.empty:
        st.info("No telemetry is available for replay.")
        return
    try:
        payload = build_unity_payload(telemetry)
        template = (ASSETS / "exo_replay_3d.html").read_text(encoding="utf-8")
        three = (ASSETS / "vendor" / "three.min.js").read_text(encoding="utf-8")
    except (ValueError, KeyError, OSError) as exc:
        st.warning(f"3D replay unavailable: {exc}")
        return

    # Inline the bundled library because the component runs in its own iframe.
    template = template.replace(
        '<script src="./vendor/three.min.js"></script>',
        "<script>" + three.replace("</script", "<\\/script") + "</script>",
    )
    template = template.replace("Simulated / Test Rig", "Test rig / session replay")
    template = template.replace(
        "window.setExoPose = setExoPose;",
        """window.setExoPose = setExoPose;
      window.setExoStatus = function(level) {
        const color = level === "critical" ? 0xef4444 : level === "warning" ? 0xf59e0b : 0x06b6d4;
        Object.values(statusColors).forEach(material => {
          material.color.setHex(color);
          material.emissive.setHex(color);
        });
      };""",
    )
    frames = json.dumps(payload["frames"], allow_nan=False).replace("<", "\u003c")
    playback = """
    <script>
    (function() {
      const frames = FRAMES_DATA;
      if (!frames.length || !window.setExoPose) return;
      const panel = document.querySelector(".controls-panel");
      const controls = document.createElement("div");
      controls.style.cssText = "margin-top:14px;display:grid;gap:8px";
      controls.innerHTML = '<strong>Session playback</strong><button type="button">Play</button><input type="range" min="0" step="1" value="0"><span></span>';
      panel.appendChild(controls);
      const button = controls.querySelector("button");
      const seek = controls.querySelector("input");
      const label = controls.querySelector("span");
      seek.max = frames.length - 1;
      let index = 0, playing = false, started = 0, startTime = 0;
      function show(i) {
        index = Math.max(0, Math.min(frames.length - 1, i));
        const frame = frames[index];
        window.setExoPose(frame);
        if (window.setExoStatus) window.setExoStatus(frame.alert_level);
        seek.value = index;
        label.textContent = Number(frame.t).toFixed(2) + " s · " + frame.alert_level;
      }
      function stop() { playing = false; button.textContent = "Play"; }
      function tick(now) {
        if (!playing) return;
        const time = startTime + (now - started) / 1000;
        let lo = index, hi = frames.length - 1;
        while (lo < hi) {
          const mid = Math.ceil((lo + hi) / 2);
          if (frames[mid].t <= time) lo = mid; else hi = mid - 1;
        }
        show(lo);
        if (index === frames.length - 1) { stop(); return; }
        requestAnimationFrame(tick);
      }
      button.onclick = function() {
        if (playing) { stop(); return; }
        if (index === frames.length - 1) show(0);
        playing = true; button.textContent = "Pause";
        started = performance.now(); startTime = frames[index].t;
        requestAnimationFrame(tick);
      };
      seek.oninput = function() { stop(); show(Number(seek.value)); };
      show(0);
    })();
    </script>
    """.replace("FRAMES_DATA", frames)
    components.html(template.replace("</body>", playback + "</body>"), height=650, scrolling=False)
