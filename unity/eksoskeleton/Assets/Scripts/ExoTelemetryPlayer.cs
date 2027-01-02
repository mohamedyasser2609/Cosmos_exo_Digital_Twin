using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.Networking;

namespace CosmosBionics.DigitalTwin
{
    /// <summary>
    /// AI 1 + AI 4 50 Hz Digital Twin Player for Cosmos Bionics Exoskeleton (M3-3 &amp; M3-4).
    /// Supports offline StreamingAssets replay, live MQTT frame injection, human-like secondary
    /// gait motion, stance-foot forward walking, Hof (2005) inverted-pendulum/XCoM balance
    /// recovery, and full physics ragdoll falls while enforcing Cosmos Bionics guardrails:
    /// - Clinical decision-support only (requires_clinician_signoff = true)
    /// - Explicit provenance (measured / calculated / simulated / simulated_physics)
    /// - Strict separation of robot_* actuator angles from anatomical_* joint angles
    /// </summary>
    public class ExoTelemetryPlayer : MonoBehaviour
    {
        public enum AlertSeverity
        {
            Nominal,
            Warning,
            Critical
        }

        public enum TripState
        {
            None,
            Stumbling,
            PreFall,
            Ragdoll,
            Restoring
        }

        public enum CameraPreset
        {
            FollowOrbit,
            Sagittal,
            Frontal,
            Cinematic
        }

        [Header("Offline Bundle")]
        [Tooltip("Relative to Application.streamingAssetsPath")]
        public string bundleFileName = "exo_replay_bundle.json";

        [Header("Joint Pivots & Foot Contacts (Auto-discovered under Eksoskeleton0.1 if empty)")]
        public Transform hipL;
        public Transform hipR;
        public Transform kneeL;
        public Transform kneeR;
        public Transform footL;
        public Transform footR;

        [Header("Joint Rotation Axes & Signs (0 deg rest pose)")]
        [Tooltip("Local axis for sagittal hip flexion/extension (default local X)")]
        public Vector3 hipRotationAxis = Vector3.right;
        [Tooltip("Local axis for sagittal knee flexion/extension (default local X)")]
        public Vector3 kneeRotationAxis = Vector3.right;
        [Tooltip("Sign for hip flexion (+angle swings thigh forward toward +Z). Default -1 for Eksoskeleton0.1.fbx")]
        public float hipAxisSign = -1f;
        [Tooltip("Sign for knee flexion (+angle bends shin backward toward -Z). Default +1 for Eksoskeleton0.1.fbx")]
        public float kneeAxisSign = 1f;

        [Header("Forward Locomotion, Balance & Ragdoll")]
        public ClinicalGaitLabEnvironment gaitLab;
        [Tooltip("Advance exoskeleton forward along the walkway using stance-foot odometry.")]
        public bool enableForwardWalking = true;
        [Tooltip("When clicking the walkway floor, place a severe trip block (true) or low stumble edge (false).")]
        public bool clickPlacesSevereObstacle = true;
        public BalanceSettings balance = new BalanceSettings();
        public ExoFallResponse fallResponse = ExoFallResponse.ProtectiveCrouch;

        [Header("Playback")]
        public bool autoPlay = true;
        public bool loop = true;
        [Range(0.25f, 2.0f)]
        public float playbackSpeed = 1.0f;

        [Header("Camera Orbit & Presets (Right-Drag + Scroll, Key V Cycles Presets)")]
        public Camera targetCamera;
        public CameraPreset cameraPreset = CameraPreset.FollowOrbit;
        public Vector3 focusOffset = new Vector3(0f, 0.95f, 0f);
        public float orbitDistance = 3.1f;
        public float orbitYaw = 128f;
        public float orbitPitch = 14f;
        public float orbitSensitivity = 0.25f;
        public float zoomSensitivity = 0.002f;

        [Header("Clinical & Hardware Alert Colors (device_limits.yaml)")]
        public Color nominalColor = new Color(0.024f, 0.714f, 0.831f, 1f); // #06B6D4 Steel-Cyan
        public Color warningColor = new Color(0.961f, 0.620f, 0.043f, 1f); // #F59E0B Amber
        public Color criticalColor = new Color(0.937f, 0.267f, 0.267f, 1f); // #EF4444 Red
        public float defaultTempMaxC = 65.0f;
        public float defaultCurrentMaxA = 12.0f;
        public float defaultAsymMaxPct = 15.0f;
        public float defaultFatigueMaxPct = 15.0f;

        [Header("Live Streaming & Stale Watchdog")]
        [Tooltip("Target jitter-buffer delay (seconds) for smooth timestamp-based interpolation.")]
        [Range(0.02f, 0.25f)]
        public float liveBufferDelaySeconds = 0.06f;
        [Tooltip("Seconds without incoming MQTT frames before marking the live stream stale.")]
        [Range(0.25f, 5.0f)]
        public float liveStaleTimeoutSeconds = 1.0f;

        [Header("HUD Display")]
        [Range(0.75f, 2.5f)]
        public float hudScale = 1.10f;

        // Public mode & status hooks for MqttTelemetryClient (Phase C)
        public bool IsLiveMqttMode { get; private set; }
        public bool HasMqttClient => _mqttStatusProvider != null;
        public string MqttConnectionStatus { get; set; } = "Not Attached";
        public string MqttBrokerLabel { get; set; } = "127.0.0.1:1883";
        public string MqttTopicLabel { get; set; } = "cosmos/exo/telemetry";
        public string MqttLastError { get; set; } = "";
        public string MqttSniffSummary { get; set; } = "";
        public bool MqttIsConnected { get; set; }
        public event Action<bool> OnLiveModeToggled;
        public event Action OnMqttReconnectRequested;

        private Func<string> _mqttStatusProvider;

        // Modular subsystems
        private ExoVisualStyler _styler;
        private HumanGaitSecondaryMotion _secondary;
        private ExoRagdollController _ragdoll;

        // Rest-pose transforms captured at Awake
        private Vector3 _restRootPos;
        private Quaternion _restRootRot = Quaternion.identity;
        private Quaternion _restHipL = Quaternion.identity;
        private Quaternion _restHipR = Quaternion.identity;
        private Quaternion _restKneeL = Quaternion.identity;
        private Quaternion _restKneeR = Quaternion.identity;
        private float _restSoleLocalOffsetY = 0.01f;

        // Per-joint motor material instances (URP _BaseColor + _EmissionColor)
        private readonly List<Material> _hipLMats = new List<Material>();
        private readonly List<Material> _hipRMats = new List<Material>();
        private readonly List<Material> _kneeLMats = new List<Material>();
        private readonly List<Material> _kneeRMats = new List<Material>();

        private ExoReplayBundle _bundle;
        private int _scenarioIndex;
        private int _frameIndex;
        private float _playbackTimer;
        private bool _isPlaying;
        private string _loadError = "";

        // Current displayed telemetry state
        private float _curHipL;
        private float _curHipR;
        private float _curKneeL;
        private float _curKneeR;
        private float _curTempC = 38.0f;
        private float _curCurrentA = 4.5f;
        private string _curErrorCode = "NONE";
        private bool _curAsymFlag;
        private bool _curFatigueFlag;
        private string _curProvenance = "simulated";
        private string _curAngleDomain = "robot_actuator";
        private string _curPatientId = "";
        private string _curSessionId = "";
        private string _curBackendAlertLevel = "";
        private ExoAlert[] _curLiveAlerts;
        private ExoJointHealthSet _curJointHealth;
        private AlertSeverity _curSeverity = AlertSeverity.Nominal;
        private int _liveFrameCount;

        // Live timestamp jitter buffer & stale watchdog
        private readonly List<LiveTelemetryFrame> _liveBuffer = new List<LiveTelemetryFrame>(128);
        private double _livePlaybackTime;
        private bool _hasLivePlaybackClock;
        private float _lastLivePacketTime;
        private bool _isLiveStreamStale;

        // Stance-foot forward odometry & speed tracking
        private bool _hasPrevRelFeet;
        private Vector3 _prevRelFootL;
        private Vector3 _prevRelFootR;
        private Vector3 _prevWorldSoleL;
        private Vector3 _prevWorldSoleR;
        private bool _hasPrevWorldSoles;
        private float _prevRootZ;
        private float _smoothedForwardSpeed;

        // Balance model & ragdoll perturbation state
        private TripState _tripState = TripState.None;
        private float _tripTimer;
        private bool _trippedLeftFoot;
        private bool _trippedFootArrested;
        private float _tripPitchDeg;
        private float _tripHipOffsetL;
        private float _tripHipOffsetR;
        private float _tripKneeOffsetL;
        private float _tripKneeOffsetR;
        private bool _hasBalanceOutcome;
        private BalanceOutcome _balanceOutcome;
        private string _tripStatusMessage = "";

        // Camera & HUD state
        private float _initYaw;
        private float _initPitch;
        private float _initDist;
        private Vector3 _smoothCamPivot;
        private Vector3 _camPivotVel;
        private bool _hasCamPivot;
        private bool _showHud = true;
        private GUIStyle _panelStyle;
        private GUIStyle _titleStyle;
        private GUIStyle _labelStyle;
        private GUIStyle _boldStyle;
        private GUIStyle _pillStyle;
        private GUIStyle _buttonStyle;
        private Texture2D _panelBgTex;
        private Vector2 _leftScroll;
        private Vector2 _rightScroll;
        private Rect _leftPanelScreenRect;
        private Rect _rightPanelScreenRect;

        private static readonly int BaseColorId = Shader.PropertyToID("_BaseColor");
        private static readonly int ColorId = Shader.PropertyToID("_Color");
        private static readonly int EmissionColorId = Shader.PropertyToID("_EmissionColor");

        private void Awake()
        {
            // 1. Cache rest root transform
            _restRootPos = transform.position;
            _restRootRot = transform.localRotation;
            _prevRootZ = _restRootPos.z;

            // 2. Apply PBR material remap FIRST (so motor materials exist before player instances them)
            _styler = GetComponent<ExoVisualStyler>();
            if (_styler == null) _styler = gameObject.AddComponent<ExoVisualStyler>();
            _styler.ApplyMaterials(transform);

            // 3. Auto-discover joints
            AutoDiscoverJoints();

            // 4. Initialize secondary motion pivots (UpperBody_Pivot, ArmPivot_L/R)
            _secondary = GetComponent<HumanGaitSecondaryMotion>();
            if (_secondary == null) _secondary = gameObject.AddComponent<HumanGaitSecondaryMotion>();
            _secondary.Initialize(this);

            // 5. Capture rest pose
            CaptureRestPose();

            // 6. Auto-discover per-joint motor material instances
            AutoDiscoverMotorMaterials();

            // 7. Ensure clinical gait-lab environment is built
            EnsureEnvironment();

            // 8. Build ragdoll bodies, colliders, and anatomically limited joints at rest pose
            _ragdoll = GetComponent<ExoRagdollController>();
            if (_ragdoll == null) _ragdoll = gameObject.AddComponent<ExoRagdollController>();
            _ragdoll.Build(this, _secondary);

            if (targetCamera == null)
            {
                targetCamera = Camera.main;
            }

            _initYaw = orbitYaw;
            _initPitch = orbitPitch;
            _initDist = orbitDistance;
        }

        private void Start()
        {
            LoadOfflineBundle();
            _isPlaying = autoPlay;
            if (_styler != null)
            {
                _styler.ApplySceneLook(targetCamera, transform);
            }
            UpdateOrbitCamera(immediate: true);
        }

        private void OnDestroy()
        {
            if (_panelBgTex != null)
            {
                Destroy(_panelBgTex);
                _panelBgTex = null;
            }
        }

        private void EnsureEnvironment()
        {
            if (gaitLab == null)
            {
                gaitLab = FindAnyObjectByType<ClinicalGaitLabEnvironment>();
            }
            if (gaitLab == null)
            {
                var envHost = new GameObject("Cosmos_GaitLab_Host");
                gaitLab = envHost.AddComponent<ClinicalGaitLabEnvironment>();
            }
            gaitLab.EnsureBuilt();
        }

        public void RegisterMqttClient(Func<string> statusProvider)
        {
            _mqttStatusProvider = statusProvider;
        }

        public void SetLiveMqttMode(bool live)
        {
            IsLiveMqttMode = live;
            _liveBuffer.Clear();
            _hasLivePlaybackClock = false;
            _isLiveStreamStale = false;
            _liveFrameCount = 0;
            _curLiveAlerts = null;
            _curJointHealth = null;
            _curBackendAlertLevel = "";
            ResetWalkPosition();
            if (!live)
            {
                ApplyCurrentOfflineFrame();
            }
            OnLiveModeToggled?.Invoke(live);
        }

        /// <summary>
        /// Enqueue a timestamped live 50 Hz telemetry frame into the jitter buffer.
        /// </summary>
        public void EnqueueLiveFrame(LiveTelemetryFrame frame)
        {
            if (!IsLiveMqttMode)
            {
                return;
            }

            _lastLivePacketTime = Time.unscaledTime;
            _isLiveStreamStale = false;
            _liveFrameCount++;

            bool sessionChanged = !string.IsNullOrEmpty(frame.sessionId) &&
                                  !string.IsNullOrEmpty(_curSessionId) &&
                                  !string.Equals(frame.sessionId, _curSessionId, StringComparison.Ordinal);

            if (sessionChanged || (frame.hasTimestamp && _liveBuffer.Count > 0 && frame.timestampSec < _liveBuffer[_liveBuffer.Count - 1].timestampSec - 1.0f))
            {
                _liveBuffer.Clear();
                _hasLivePlaybackClock = false;
            }

            if (!frame.hasTimestamp)
            {
                frame.timestampSec = _liveBuffer.Count > 0
                    ? _liveBuffer[_liveBuffer.Count - 1].timestampSec + (1f / 50f)
                    : 0f;
            }

            // Insert sorted by timestamp, ignoring duplicates
            int insertIdx = _liveBuffer.Count;
            while (insertIdx > 0 && _liveBuffer[insertIdx - 1].timestampSec > frame.timestampSec)
            {
                insertIdx--;
            }

            if (insertIdx > 0 && Mathf.Abs(_liveBuffer[insertIdx - 1].timestampSec - frame.timestampSec) < 1e-4f)
            {
                _liveBuffer[insertIdx - 1] = frame;
            }
            else
            {
                _liveBuffer.Insert(insertIdx, frame);
            }

            while (_liveBuffer.Count > 128)
            {
                _liveBuffer.RemoveAt(0);
            }

            if (!_hasLivePlaybackClock)
            {
                _livePlaybackTime = frame.timestampSec - liveBufferDelaySeconds;
                _hasLivePlaybackClock = true;
            }
        }

        /// <summary>
        /// Backwards-compatible entry point for injecting a single live frame.
        /// </summary>
        public void ApplyLiveFrame(
            float hipLDeg,
            float hipRDeg,
            float kneeLDeg,
            float kneeRDeg,
            float motorTempC,
            float motorCurrentA,
            string errorCode,
            bool asymFlag,
            bool fatigueFlag,
            string provenanceLabel,
            string angleDomainLabel,
            bool smoothAngles,
            float smoothLerpFactor = 0.45f)
        {
            EnqueueLiveFrame(new LiveTelemetryFrame
            {
                hasTimestamp = false,
                hipL = hipLDeg,
                hipR = hipRDeg,
                kneeL = kneeLDeg,
                kneeR = kneeRDeg,
                motorTempC = motorTempC,
                motorCurrentA = motorCurrentA,
                errorCode = errorCode,
                asymFlag = asymFlag,
                fatigueFlag = fatigueFlag,
                provenance = provenanceLabel,
                angleDomain = angleDomainLabel
            });
        }

        private void StepLivePlayback()
        {
            if (_liveFrameCount == 0)
            {
                return;
            }

            if ((Time.unscaledTime - _lastLivePacketTime) > liveStaleTimeoutSeconds)
            {
                _isLiveStreamStale = true;
            }

            if (_liveBuffer.Count == 0)
            {
                return;
            }

            if (!_isLiveStreamStale)
            {
                double latestTs = _liveBuffer[_liveBuffer.Count - 1].timestampSec;
                double targetClock = latestTs - liveBufferDelaySeconds;
                _livePlaybackTime += Time.unscaledDeltaTime;

                double drift = targetClock - _livePlaybackTime;
                if (Math.Abs(drift) > 0.25)
                {
                    _livePlaybackTime = targetClock;
                }
                else
                {
                    _livePlaybackTime += drift * Mathf.Clamp01(Time.unscaledDeltaTime * 3.0f);
                }
            }

            LiveTelemetryFrame f0 = _liveBuffer[0];
            LiveTelemetryFrame f1 = _liveBuffer[_liveBuffer.Count - 1];
            float alpha = 0f;

            if (_liveBuffer.Count == 1 || _livePlaybackTime <= f0.timestampSec)
            {
                f1 = f0;
            }
            else if (_livePlaybackTime >= f1.timestampSec)
            {
                f0 = f1;
            }
            else
            {
                for (int i = 0; i < _liveBuffer.Count - 1; i++)
                {
                    if (_liveBuffer[i].timestampSec <= _livePlaybackTime && _livePlaybackTime <= _liveBuffer[i + 1].timestampSec)
                    {
                        f0 = _liveBuffer[i];
                        f1 = _liveBuffer[i + 1];
                        float span = Mathf.Max(1e-5f, f1.timestampSec - f0.timestampSec);
                        alpha = Mathf.Clamp01((float)((_livePlaybackTime - f0.timestampSec) / span));
                        break;
                    }
                }
            }

            _curHipL = Mathf.LerpAngle(f0.hipL, f1.hipL, alpha);
            _curHipR = Mathf.LerpAngle(f0.hipR, f1.hipR, alpha);
            _curKneeL = Mathf.LerpAngle(f0.kneeL, f1.kneeL, alpha);
            _curKneeR = Mathf.LerpAngle(f0.kneeR, f1.kneeR, alpha);

            LiveTelemetryFrame active = alpha >= 0.5f ? f1 : f0;
            _curTempC = active.motorTempC;
            _curCurrentA = active.motorCurrentA;
            _curErrorCode = string.IsNullOrWhiteSpace(active.errorCode) ? "NONE" : active.errorCode.Trim();
            _curAsymFlag = active.asymFlag;
            _curFatigueFlag = active.fatigueFlag;
            _curProvenance = string.IsNullOrWhiteSpace(active.provenance) ? "measured" : active.provenance;
            _curAngleDomain = string.IsNullOrWhiteSpace(active.angleDomain) ? "robot_actuator" : active.angleDomain;
            if (!string.IsNullOrWhiteSpace(active.patientId)) _curPatientId = active.patientId;
            if (!string.IsNullOrWhiteSpace(active.sessionId)) _curSessionId = active.sessionId;
            _curBackendAlertLevel = active.alertLevel ?? "";
            _curLiveAlerts = active.alerts;
            if (active.jointHealth != null && active.jointHealth.HasAny) _curJointHealth = active.jointHealth;

            // Prune consumed frames while keeping at least 2 for interpolation
            while (_liveBuffer.Count > 2 && _liveBuffer[1].timestampSec < _livePlaybackTime - 0.5)
            {
                _liveBuffer.RemoveAt(0);
            }

            if (_tripState == TripState.Stumbling || _tripState == TripState.PreFall)
            {
                UpdatePerturbationPlayback(Time.deltaTime);
                if (_tripState == TripState.Ragdoll) return;
            }

            ApplyPoseAndWalk(_curHipL, _curHipR, _curKneeL, _curKneeR, stepOdometry: !_isLiveStreamStale, _curBackendAlertLevel);
        }

        private void Update()
        {
            HandleOrbitAndInteractions();

            if (_tripState == TripState.Ragdoll)
            {
                // Keep simulated fall state separate from hardware telemetry (_curCurrentA / _curErrorCode)
                _curSeverity = EvaluateSeverity(_curTempC, _curCurrentA, _curErrorCode, _curAsymFlag, _curFatigueFlag, _curBackendAlertLevel);
            }
            else if (_tripState == TripState.Restoring)
            {
                _curSeverity = EvaluateSeverity(_curTempC, _curCurrentA, _curErrorCode, _curAsymFlag, _curFatigueFlag, _curBackendAlertLevel);
            }
            else
            {
                if (!IsLiveMqttMode)
                {
                    StepOfflineReplay();
                }
                else
                {
                    StepLivePlayback();
                }
            }

            UpdateForwardSpeedTracker(Time.deltaTime);
            UpdateOrbitCamera(immediate: false);
            UpdateJointAlertVisuals(_curSeverity);
        }

        private void UpdateForwardSpeedTracker(float dt)
        {
            if (dt <= 1e-5f) return;
            float currZ = transform.position.z;
            float instSpeed = Mathf.Max(0f, (currZ - _prevRootZ) / dt);
            if (instSpeed < 5.0f)
            {
                _smoothedForwardSpeed = Mathf.Lerp(_smoothedForwardSpeed, instSpeed, Mathf.Clamp01(dt * 6f));
            }
            _prevRootZ = currZ;
        }

        private void HandleOrbitAndInteractions()
        {
            var kb = Keyboard.current;
            if (kb != null)
            {
                if (kb.hKey.wasPressedThisFrame) _showHud = !_showHud;
                if (kb.spaceKey.wasPressedThisFrame && !IsLiveMqttMode && _tripState != TripState.Ragdoll && _tripState != TripState.Restoring)
                {
                    _isPlaying = !_isPlaying;
                }
                if (kb.tKey.wasPressedThisFrame) SpawnObstacleAhead(severe: false);
                if (kb.yKey.wasPressedThisFrame) TriggerManualTrip();
                if (kb.pKey.wasPressedThisFrame) TriggerPushPerturbation();
                if (kb.rKey.wasPressedThisFrame) RecoverFromTrip();
                if (kb.cKey.wasPressedThisFrame && gaitLab != null) gaitLab.ClearObstacles();
                if (kb.vKey.wasPressedThisFrame) CycleCameraPreset();
            }

            var mouse = Mouse.current;
            if (mouse == null || targetCamera == null)
            {
                return;
            }

            if (mouse.rightButton.isPressed)
            {
                Vector2 delta = mouse.delta.ReadValue();
                if (delta.sqrMagnitude > 0.0001f)
                {
                    cameraPreset = CameraPreset.FollowOrbit;
                    orbitYaw += delta.x * orbitSensitivity;
                    orbitPitch = Mathf.Clamp(orbitPitch - delta.y * orbitSensitivity, -20f, 75f);
                }
            }

            float scrollY = mouse.scroll.ReadValue().y;
            if (Mathf.Abs(scrollY) > 0.01f)
            {
                orbitDistance = Mathf.Clamp(orbitDistance - scrollY * zoomSensitivity, 1.25f, 7.5f);
            }

            // Left-Click on walkway places an interactive obstacle (skip if clicking over HUD panels)
            if (mouse.leftButton.wasPressedThisFrame && gaitLab != null)
            {
                Vector2 mPos = mouse.position.ReadValue();
                Vector2 guiMousePos = new Vector2(mPos.x, Screen.height - mPos.y);
                bool overHud = _showHud && (_leftPanelScreenRect.Contains(guiMousePos) || _rightPanelScreenRect.Contains(guiMousePos));
                if (!overHud)
                {
                    Ray ray = targetCamera.ScreenPointToRay(mPos);
                    Plane floorPlane = new Plane(Vector3.up, Vector3.zero);
                    if (floorPlane.Raycast(ray, out float enter))
                    {
                        Vector3 hitPt = ray.GetPoint(enter);
                        if (Mathf.Abs(hitPt.x) <= gaitLab.walkwayWidth * 0.5f &&
                            hitPt.z >= gaitLab.walkwayStartZ &&
                            hitPt.z <= gaitLab.walkwayStartZ + gaitLab.walkwayLength)
                        {
                            gaitLab.SpawnObstacle(hitPt, clickPlacesSevereObstacle);
                        }
                    }
                }
            }
        }

        private void CycleCameraPreset()
        {
            int next = ((int)cameraPreset + 1) % 4;
            cameraPreset = (CameraPreset)next;
        }

        private void CycleFallResponse()
        {
            int next = ((int)fallResponse + 1) % 3;
            fallResponse = (ExoFallResponse)next;
        }

        private void UpdateOrbitCamera(bool immediate)
        {
            if (targetCamera == null) return;

            float dt = Time.deltaTime;
            float rate = Mathf.Clamp01(dt * 4f);

            switch (cameraPreset)
            {
                case CameraPreset.Sagittal:
                    orbitYaw = Mathf.LerpAngle(orbitYaw, 90f, rate);
                    orbitPitch = Mathf.Lerp(orbitPitch, 8f, rate);
                    orbitDistance = Mathf.Lerp(orbitDistance, 3.4f, rate);
                    break;
                case CameraPreset.Frontal:
                    orbitYaw = Mathf.LerpAngle(orbitYaw, 180f, rate);
                    orbitPitch = Mathf.Lerp(orbitPitch, 10f, rate);
                    orbitDistance = Mathf.Lerp(orbitDistance, 3.6f, rate);
                    break;
                case CameraPreset.Cinematic:
                    orbitYaw += 8f * dt;
                    orbitPitch = Mathf.Lerp(orbitPitch, 12f, rate);
                    orbitDistance = Mathf.Lerp(orbitDistance, 3.2f, rate);
                    break;
            }

            Vector3 targetPivot = (_tripState == TripState.Ragdoll || _tripState == TripState.Restoring) && _ragdoll != null
                ? _ragdoll.TorsoCenterOfMass + new Vector3(0f, 0.2f, 0f)
                : transform.position + focusOffset;

            if (immediate || !_hasCamPivot)
            {
                _smoothCamPivot = targetPivot;
                _camPivotVel = Vector3.zero;
                _hasCamPivot = true;
            }
            else
            {
                _smoothCamPivot = Vector3.SmoothDamp(_smoothCamPivot, targetPivot, ref _camPivotVel, 0.15f);
            }

            Quaternion rot = Quaternion.Euler(orbitPitch, orbitYaw, 0f);
            Vector3 pos = _smoothCamPivot + rot * (Vector3.back * orbitDistance);
            targetCamera.transform.position = pos;
            targetCamera.transform.LookAt(_smoothCamPivot);
        }

        private void ResetCamera()
        {
            cameraPreset = CameraPreset.FollowOrbit;
            orbitYaw = _initYaw;
            orbitPitch = _initPitch;
            orbitDistance = _initDist;
            UpdateOrbitCamera(immediate: true);
        }

        public void ResetWalkPosition()
        {
            if (_ragdoll != null)
            {
                _ragdoll.ForceImmediateKinematicReset();
            }

            transform.position = _restRootPos;
            transform.localRotation = _restRootRot;
            _prevRootZ = _restRootPos.z;
            _smoothedForwardSpeed = 0f;
            _hasPrevRelFeet = false;
            _hasPrevWorldSoles = false;

            _tripState = TripState.None;
            _tripTimer = 0f;
            _tripPitchDeg = 0f;
            _tripHipOffsetL = 0f;
            _tripHipOffsetR = 0f;
            _tripKneeOffsetL = 0f;
            _tripKneeOffsetR = 0f;
            _tripStatusMessage = "";
            _hasBalanceOutcome = false;

            if (_secondary != null) _secondary.ResetSmoothing();
            if (gaitLab != null) gaitLab.ResetObstacleTriggers();

            if (!IsLiveMqttMode)
            {
                _frameIndex = 0;
                _playbackTimer = 0f;
                _isPlaying = autoPlay;
            }
        }

        public void SpawnObstacleAhead(bool severe)
        {
            EnsureEnvironment();
            enableForwardWalking = true;
            if (!IsLiveMqttMode && _tripState == TripState.None) _isPlaying = true;
            Vector3 pos = new Vector3(0f, 0f, transform.position.z + 1.05f);
            gaitLab.SpawnObstacle(pos, severe);
        }

        public void TriggerManualTrip()
        {
            bool leftSwing = _curHipL >= _curHipR;
            BeginPerturbation(1.0f, leftSwing, footArrested: true, source: "Manual Trip");
        }

        public void TriggerPushPerturbation()
        {
            bool leftSwing = _curHipL >= _curHipR;
            BeginPerturbation(0.6f, leftSwing, footArrested: false, source: "Posterior Push");
        }

        public void BeginPerturbation(float severity, bool leftFoot, bool footArrested, string source)
        {
            if (_tripState == TripState.Ragdoll || _tripState == TripState.Restoring) return;

            _trippedLeftFoot = leftFoot;
            _trippedFootArrested = footArrested;
            _tripTimer = 0f;

            _balanceOutcome = BalanceRecoveryModel.Simulate(balance, _smoothedForwardSpeed, severity);
            _hasBalanceOutcome = true;

            _tripState = _balanceOutcome.willFall ? TripState.PreFall : TripState.Stumbling;
            _tripStatusMessage = _balanceOutcome.willFall
                ? $"UNRECOVERABLE PERTURBATION ({source}) — Fall Onset Predicted"
                : $"STUMBLE ({source}) — Compensatory Step Recovery";
        }

        private void UpdatePerturbationPlayback(float dt)
        {
            if (_tripState != TripState.Stumbling && _tripState != TripState.PreFall) return;

            _tripTimer += dt;
            float[] pitchSamples = _balanceOutcome.pitchDeg;
            float sampleDt = _balanceOutcome.dt > 1e-5f ? _balanceOutcome.dt : (1f / 120f);

            float pitchDeg = 0f;
            if (pitchSamples != null && pitchSamples.Length > 0)
            {
                float fIdx = _tripTimer / sampleDt;
                int i0 = Mathf.Clamp(Mathf.FloorToInt(fIdx), 0, pitchSamples.Length - 1);
                int i1 = Mathf.Clamp(i0 + 1, 0, pitchSamples.Length - 1);
                float frac = Mathf.Clamp01(fIdx - i0);
                pitchDeg = Mathf.Lerp(pitchSamples[i0], pitchSamples[i1], frac);
            }

            _tripPitchDeg = pitchDeg;
            ApplyTrippedLegOffsets(hipDelta: -0.6f * pitchDeg, kneeDelta: 1.4f * pitchDeg);

            if (_tripState == TripState.PreFall && _tripTimer >= _balanceOutcome.fallOnsetTime)
            {
                _tripState = TripState.Ragdoll;
                _tripStatusMessage = "FALL DETECTED (SIMULATED_PHYSICS) — Clinician Review Required";
                if (!IsLiveMqttMode) _isPlaying = false;
                if (_ragdoll != null)
                {
                    _ragdoll.BeginFall(_trippedLeftFoot, _trippedFootArrested, _balanceOutcome.pitchRateAtOnsetRad, fallResponse);
                }
                return;
            }

            if (_tripState == TripState.Stumbling)
            {
                float totalDur = pitchSamples != null ? pitchSamples.Length * sampleDt : 0f;
                if (_tripTimer >= totalDur)
                {
                    _tripState = TripState.None;
                    _tripPitchDeg = 0f;
                    ApplyTrippedLegOffsets(0f, 0f);
                    _tripStatusMessage = "";
                }
            }
        }

        public void RecoverFromTrip()
        {
            if (_tripState == TripState.None || _tripState == TripState.Restoring) return;

            if (_tripState == TripState.Ragdoll || _tripState == TripState.PreFall)
            {
                _tripState = TripState.Restoring;
                _tripStatusMessage = "Clinician Recovery — Blending Back to Standing";
                _tripPitchDeg = 0f;
                ApplyTrippedLegOffsets(0f, 0f);

                float minZ = gaitLab != null ? gaitLab.walkwayStartZ + 0.5f : -2.5f;
                float maxZ = gaitLab != null ? gaitLab.walkwayStartZ + gaitLab.walkwayLength - 2.5f : 18.5f;
                float targetZ = _ragdoll != null
                    ? Mathf.Clamp(_ragdoll.TorsoCenterOfMass.z, minZ, maxZ)
                    : Mathf.Clamp(transform.position.z, minZ, maxZ);
                Vector3 targetRootPos = new Vector3(0f, _restRootPos.y, targetZ);

                if (_ragdoll != null)
                {
                    _ragdoll.BeginRestore(1.2f, targetRootPos, _restRootRot, () =>
                    {
                        _tripState = TripState.None;
                        _tripStatusMessage = "";
                        _hasBalanceOutcome = false;
                        _hasPrevRelFeet = false;
                        _hasPrevWorldSoles = false;
                        _prevRootZ = transform.position.z;
                        if (_secondary != null) _secondary.ResetSmoothing();
                        if (!IsLiveMqttMode) _isPlaying = true;
                    });
                }
                else
                {
                    _tripState = TripState.None;
                    if (!IsLiveMqttMode) _isPlaying = true;
                }
            }
            else
            {
                _tripState = TripState.None;
                _tripPitchDeg = 0f;
                ApplyTrippedLegOffsets(0f, 0f);
                _tripStatusMessage = "";
            }
        }

        private void ApplyTrippedLegOffsets(float hipDelta, float kneeDelta)
        {
            if (_trippedLeftFoot)
            {
                _tripHipOffsetL = hipDelta;
                _tripKneeOffsetL = kneeDelta;
                _tripHipOffsetR = 0f;
                _tripKneeOffsetR = 0f;
            }
            else
            {
                _tripHipOffsetR = hipDelta;
                _tripKneeOffsetR = kneeDelta;
                _tripHipOffsetL = 0f;
                _tripKneeOffsetL = 0f;
            }
        }

        private void AutoDiscoverJoints()
        {
            if (hipL == null) hipL = FindChildRecursive(transform, "Hip_L");
            if (hipR == null) hipR = FindChildRecursive(transform, "Hip_R");
            if (kneeL == null) kneeL = FindChildRecursive(transform, "Knee_L");
            if (kneeR == null) kneeR = FindChildRecursive(transform, "Knee_R");
            if (footL == null)
            {
                footL = FindChildRecursive(transform, "Footplate_L");
                if (footL == null) footL = FindChildRecursive(transform, "Ankle_L");
            }
            if (footR == null)
            {
                footR = FindChildRecursive(transform, "Footplate_R");
                if (footR == null) footR = FindChildRecursive(transform, "Ankle_R");
            }
        }

        private void CaptureRestPose()
        {
            if (hipL != null) _restHipL = hipL.localRotation;
            if (hipR != null) _restHipR = hipR.localRotation;
            if (kneeL != null) _restKneeL = kneeL.localRotation;
            if (kneeR != null) _restKneeR = kneeR.localRotation;

            if (footL != null && footR != null)
            {
                _restSoleLocalOffsetY = Mathf.Min(footL.position.y, footR.position.y) - transform.position.y;
            }
        }

        private void AutoDiscoverMotorMaterials()
        {
            CollectMotorMaterials(new[] { "Hip_Motor_Body_L", "Hip_Motor_Head_L" }, _hipLMats);
            CollectMotorMaterials(new[] { "Hip_Motor_Body_R", "Hip_Motor_Head_R" }, _hipRMats);
            CollectMotorMaterials(new[] { "Knee_Motor_Body_L", "Knee_Motor_Head_L" }, _kneeLMats);
            CollectMotorMaterials(new[] { "Knee_Motor_Body_R", "Knee_Motor_Head_R" }, _kneeRMats);
        }

        private void CollectMotorMaterials(string[] nodeNames, List<Material> dest)
        {
            dest.Clear();
            foreach (string nodeName in nodeNames)
            {
                Transform t = FindChildRecursive(transform, nodeName);
                if (t == null) continue;
                var renderer = t.GetComponent<Renderer>();
                if (renderer == null) continue;
                Material mat = renderer.material;
                if (mat != null)
                {
                    mat.EnableKeyword("_EMISSION");
                    dest.Add(mat);
                }
            }
        }

        private static Transform FindChildRecursive(Transform root, string targetName)
        {
            if (root == null) return null;
            if (string.Equals(root.name, targetName, StringComparison.Ordinal)) return root;
            for (int i = 0; i < root.childCount; i++)
            {
                Transform found = FindChildRecursive(root.GetChild(i), targetName);
                if (found != null) return found;
            }
            return null;
        }

        private void LoadOfflineBundle()
        {
#if UNITY_WEBGL && !UNITY_EDITOR
            StartCoroutine(LoadOfflineBundleWebGlCoroutine());
#else
            string path = Path.Combine(Application.streamingAssetsPath, bundleFileName);
            if (!File.Exists(path))
            {
                _loadError = $"Bundle not found: {path}";
                Debug.LogWarning($"[ExoTelemetryPlayer] {_loadError}");
                return;
            }

            try
            {
                ParseAndLoadBundleJson(File.ReadAllText(path));
            }
            catch (Exception ex)
            {
                _loadError = $"Failed to parse bundle: {ex.Message}";
                Debug.LogError($"[ExoTelemetryPlayer] {_loadError}");
            }
#endif
        }

#if UNITY_WEBGL && !UNITY_EDITOR
        private IEnumerator LoadOfflineBundleWebGlCoroutine()
        {
            string url = Application.streamingAssetsPath.TrimEnd('/') + "/" + bundleFileName;
            using (UnityWebRequest req = UnityWebRequest.Get(url))
            {
                yield return req.SendWebRequest();
                if (req.result != UnityWebRequest.Result.Success)
                {
                    _loadError = $"WebGL bundle load failed ({url}): {req.error}";
                    Debug.LogWarning($"[ExoTelemetryPlayer] {_loadError}");
                    yield break;
                }

                try
                {
                    ParseAndLoadBundleJson(req.downloadHandler.text);
                }
                catch (Exception ex)
                {
                    _loadError = $"Failed to parse WebGL bundle: {ex.Message}";
                    Debug.LogError($"[ExoTelemetryPlayer] {_loadError}");
                }
            }
        }
#endif

        private void ParseAndLoadBundleJson(string json)
        {
            _bundle = JsonUtility.FromJson<ExoReplayBundle>(json);
            if (_bundle == null || _bundle.scenarios == null || _bundle.scenarios.Length == 0)
            {
                _loadError = "Bundle parsed empty (no scenarios).";
                return;
            }

            _loadError = "";
            SelectScenario(0);
        }

        public void SelectScenario(int index)
        {
            if (_bundle == null || _bundle.scenarios == null || _bundle.scenarios.Length == 0) return;
            _scenarioIndex = Mathf.Clamp(index, 0, _bundle.scenarios.Length - 1);
            _frameIndex = 0;
            _playbackTimer = 0f;
            ResetWalkPosition();
            ApplyCurrentOfflineFrame();
        }

        private void StepOfflineReplay()
        {
            ExoScenario sc = CurrentScenario;
            if (sc == null || sc.frames == null || sc.frames.Length == 0) return;

            bool wrapped = false;
            if (_isPlaying)
            {
                float hz = sc.sampling_hz > 0.1f ? sc.sampling_hz : 50f;
                float stepDt = 1f / hz;
                _playbackTimer += Time.deltaTime * playbackSpeed;

                while (_playbackTimer >= stepDt)
                {
                    _playbackTimer -= stepDt;
                    _frameIndex++;
                    if (_frameIndex >= sc.frames.Length)
                    {
                        if (loop)
                        {
                            _frameIndex = 0;
                            wrapped = true;
                        }
                        else
                        {
                            _frameIndex = sc.frames.Length - 1;
                            _isPlaying = false;
                            break;
                        }
                    }
                }
            }

            if (wrapped)
            {
                _hasPrevRelFeet = false;
            }

            if (_tripState == TripState.Stumbling || _tripState == TripState.PreFall)
            {
                UpdatePerturbationPlayback(Time.deltaTime);
                if (_tripState == TripState.Ragdoll) return;
            }

            ApplyCurrentOfflineFrame(stepOdometry: _isPlaying && !wrapped);
        }

        private void ApplyCurrentOfflineFrame(bool stepOdometry = false)
        {
            ExoScenario sc = CurrentScenario;
            if (sc == null || sc.frames == null || sc.frames.Length == 0) return;

            _frameIndex = Mathf.Clamp(_frameIndex, 0, sc.frames.Length - 1);
            ExoFrame f = sc.frames[_frameIndex];

            _curHipL = f.hip_l;
            _curHipR = f.hip_r;
            _curKneeL = f.knee_l;
            _curKneeR = f.knee_r;
            _curTempC = f.motor_temp_c;
            _curCurrentA = f.motor_current_a;
            _curErrorCode = string.IsNullOrWhiteSpace(f.error_code) ? "NONE" : f.error_code;
            _curAsymFlag = f.asym_flag;
            _curFatigueFlag = sc.gait_summary != null && sc.gait_summary.fatigue_drop_pct > GetFatigueLimit(sc);
            _curProvenance = string.IsNullOrWhiteSpace(sc.provenance) ? "simulated" : sc.provenance;
            _curAngleDomain = string.IsNullOrWhiteSpace(sc.angle_domain) ? "robot_actuator" : sc.angle_domain;
            _curPatientId = sc.patient_id ?? "";
            _curSessionId = sc.session_id ?? "";
            _curJointHealth = sc.joint_health;
            _curBackendAlertLevel = f.alert_level ?? "";

            ApplyPoseAndWalk(_curHipL, _curHipR, _curKneeL, _curKneeR, stepOdometry, f.alert_level);
        }

        private void ApplyPoseAndWalk(
            float hipLDeg,
            float hipRDeg,
            float kneeLDeg,
            float kneeRDeg,
            bool stepOdometry,
            string frameAlertLevel = null)
        {
            if (_tripState == TripState.Ragdoll || _tripState == TripState.Restoring)
            {
                return;
            }

            float effHipL = hipLDeg + _tripHipOffsetL;
            float effHipR = hipRDeg + _tripHipOffsetR;
            float effKneeL = kneeLDeg + _tripKneeOffsetL;
            float effKneeR = kneeRDeg + _tripKneeOffsetR;

            // Compute stance weight wL BEFORE odometry (reused for secondary motion and odometry)
            float wL = 0.5f;
            if (footL != null && footR != null)
            {
                float yDiffPre = (footL.position.y - transform.position.y) - (footR.position.y - transform.position.y);
                wL = Mathf.Clamp01(0.5f - yDiffPre / 0.035f);
            }

            float pelvisYaw = 0f;
            float pelvisRoll = 0f;
            float lateralX = 0f;
            if (_secondary != null)
            {
                _secondary.ApplySecondary(
                    effHipL,
                    effHipR,
                    effKneeL,
                    effKneeR,
                    wL,
                    Time.deltaTime,
                    hipAxisSign,
                    out pelvisYaw,
                    out pelvisRoll,
                    out lateralX);
            }

            transform.localRotation =
                Quaternion.AngleAxis(_tripPitchDeg, Vector3.right) *
                Quaternion.AngleAxis(pelvisRoll, Vector3.forward) *
                Quaternion.AngleAxis(pelvisYaw, Vector3.up) *
                _restRootRot;

            if (hipL != null)
                hipL.localRotation = _restHipL * Quaternion.AngleAxis(effHipL * hipAxisSign, hipRotationAxis.normalized);
            if (hipR != null)
                hipR.localRotation = _restHipR * Quaternion.AngleAxis(effHipR * hipAxisSign, hipRotationAxis.normalized);
            if (kneeL != null)
                kneeL.localRotation = _restKneeL * Quaternion.AngleAxis(effKneeL * kneeAxisSign, kneeRotationAxis.normalized);
            if (kneeR != null)
                kneeR.localRotation = _restKneeR * Quaternion.AngleAxis(effKneeR * kneeAxisSign, kneeRotationAxis.normalized);

            if (_secondary != null)
            {
                _secondary.ApplyAnkles(effKneeL, effKneeR, wL, pelvisYaw);
            }

            if (enableForwardWalking && footL != null && footR != null)
            {
                Vector3 relL = footL.position - transform.position;
                Vector3 relR = footR.position - transform.position;

                Vector3 pos = transform.position;
                pos.x = lateralX;

                if (stepOdometry && _hasPrevRelFeet)
                {
                    float yDiff = relL.y - relR.y;
                    float odometryWL = Mathf.Clamp01(0.5f - yDiff / 0.035f);
                    float odometryWR = 1f - odometryWL;

                    float dzL = relL.z - _prevRelFootL.z;
                    float dzR = relR.z - _prevRelFootR.z;
                    float stanceBackDeltaZ = odometryWL * dzL + odometryWR * dzR;

                    if (Mathf.Abs(dzL) < 0.25f && Mathf.Abs(dzR) < 0.25f && stanceBackDeltaZ < 0f)
                    {
                        float stepSpeedScale = (_tripState == TripState.Stumbling || _tripState == TripState.PreFall) ? 0.45f : 1.0f;
                        pos.z += (-stanceBackDeltaZ) * stepSpeedScale;
                    }
                }

                float lowestRelY = Mathf.Min(relL.y, relR.y);
                float targetGroundY = _restSoleLocalOffsetY - lowestRelY;
                pos.y = Mathf.Lerp(pos.y, targetGroundY, Mathf.Clamp01(Time.deltaTime * 20f + 0.25f));

                if (gaitLab != null && pos.z > gaitLab.walkwayStartZ + gaitLab.walkwayLength - 2.0f)
                {
                    pos.z = 0f;
                    gaitLab.ResetObstacleTriggers();
                    _hasPrevWorldSoles = false;
                }

                transform.position = pos;
                _prevRelFootL = relL;
                _prevRelFootR = relR;
                _hasPrevRelFeet = true;

                Vector3 currWorldSoleL = footL.position - new Vector3(0f, _restSoleLocalOffsetY, 0f);
                Vector3 currWorldSoleR = footR.position - new Vector3(0f, _restSoleLocalOffsetY, 0f);

                if (stepOdometry && _hasPrevWorldSoles && _tripState == TripState.None && gaitLab != null)
                {
                    if (gaitLab.CheckSwingFootCollision(_prevWorldSoleL, currWorldSoleL, out var hitL))
                    {
                        BeginPerturbation(hitL.IsSevere ? 1.0f : 0.35f, leftFoot: true, footArrested: true, source: "Walkway Obstacle");
                    }
                    else if (gaitLab.CheckSwingFootCollision(_prevWorldSoleR, currWorldSoleR, out var hitR))
                    {
                        BeginPerturbation(hitR.IsSevere ? 1.0f : 0.35f, leftFoot: false, footArrested: true, source: "Walkway Obstacle");
                    }
                }

                _prevWorldSoleL = currWorldSoleL;
                _prevWorldSoleR = currWorldSoleR;
                _hasPrevWorldSoles = true;
            }
            else if (!enableForwardWalking)
            {
                Vector3 pos = transform.position;
                pos.x = lateralX;
                pos.y = _restRootPos.y;
                transform.position = pos;
            }

            _curSeverity = EvaluateSeverity(_curTempC, _curCurrentA, _curErrorCode, _curAsymFlag, _curFatigueFlag, frameAlertLevel);
        }

        private float GetTempLimit(ExoScenario sc) =>
            sc?.thresholds != null && sc.thresholds.motor_temp_max_c > 0 ? sc.thresholds.motor_temp_max_c : defaultTempMaxC;

        private float GetCurrentLimit(ExoScenario sc) =>
            sc?.thresholds != null && sc.thresholds.motor_current_peak_a > 0 ? sc.thresholds.motor_current_peak_a : defaultCurrentMaxA;

        private float GetAsymLimit(ExoScenario sc) =>
            sc?.thresholds != null && sc.thresholds.gait_asymmetry_max_pct > 0 ? sc.thresholds.gait_asymmetry_max_pct : defaultAsymMaxPct;

        private float GetFatigueLimit(ExoScenario sc) => defaultFatigueMaxPct;

        private AlertSeverity EvaluateSeverity(
            float tempC,
            float currentA,
            string errorCode,
            bool asymFlag,
            bool fatigueFlag,
            string frameAlertLevel)
        {
            ExoScenario sc = IsLiveMqttMode ? null : CurrentScenario;
            float tempLim = GetTempLimit(sc);
            float currLim = GetCurrentLimit(sc);
            float asymLim = GetAsymLimit(sc);

            bool safeErr = string.IsNullOrWhiteSpace(errorCode) ||
                           string.Equals(errorCode.Trim(), "NONE", StringComparison.OrdinalIgnoreCase);

            if (tempC > tempLim || currentA > currLim || !safeErr ||
                string.Equals(frameAlertLevel, "critical", StringComparison.OrdinalIgnoreCase))
            {
                return AlertSeverity.Critical;
            }

            bool summaryAsym = sc?.gait_summary != null && sc.gait_summary.symmetry_index > asymLim;
            if (asymFlag || fatigueFlag || summaryAsym ||
                string.Equals(frameAlertLevel, "warning", StringComparison.OrdinalIgnoreCase))
            {
                return AlertSeverity.Warning;
            }

            return AlertSeverity.Nominal;
        }

        private AlertSeverity EvaluateJointSeverity(ExoJointHealthEntry entry, AlertSeverity fallback)
        {
            if (entry == null) return fallback;
            if (!string.IsNullOrWhiteSpace(entry.status))
            {
                if (string.Equals(entry.status, "critical", StringComparison.OrdinalIgnoreCase)) return AlertSeverity.Critical;
                if (string.Equals(entry.status, "warning", StringComparison.OrdinalIgnoreCase) ||
                    string.Equals(entry.status, "inspect", StringComparison.OrdinalIgnoreCase))
                {
                    return AlertSeverity.Warning;
                }
                if (string.Equals(entry.status, "nominal", StringComparison.OrdinalIgnoreCase) ||
                    string.Equals(entry.status, "healthy", StringComparison.OrdinalIgnoreCase))
                {
                    return fallback == AlertSeverity.Critical ? AlertSeverity.Critical : AlertSeverity.Nominal;
                }
            }
            if (entry.score > 0f)
            {
                if (entry.score < 50f) return AlertSeverity.Critical;
                if (entry.score < 75f) return AlertSeverity.Warning;
            }
            return fallback;
        }

        private void GetColorsForSeverity(AlertSeverity severity, out Color baseCol, out Color emissiveCol)
        {
            switch (severity)
            {
                case AlertSeverity.Critical:
                    float pulse = 0.5f + 0.5f * Mathf.Sin(Time.time * 9f);
                    float intensity = Mathf.Lerp(0.8f, 2.8f, pulse);
                    baseCol = Color.Lerp(criticalColor * 0.7f, criticalColor, pulse);
                    emissiveCol = criticalColor * intensity;
                    break;
                case AlertSeverity.Warning:
                    baseCol = warningColor;
                    emissiveCol = warningColor * 1.15f;
                    break;
                default:
                    baseCol = nominalColor;
                    emissiveCol = nominalColor * 0.75f;
                    break;
            }
        }

        private void UpdateJointAlertVisuals(AlertSeverity globalSeverity)
        {
            AlertSeverity hipLSev = EvaluateJointSeverity(_curJointHealth?.hip_l, globalSeverity);
            AlertSeverity hipRSev = EvaluateJointSeverity(_curJointHealth?.hip_r, globalSeverity);
            AlertSeverity kneeLSev = EvaluateJointSeverity(_curJointHealth?.knee_l, globalSeverity);
            AlertSeverity kneeRSev = EvaluateJointSeverity(_curJointHealth?.knee_r, globalSeverity);

            GetColorsForSeverity(hipLSev, out Color bHL, out Color eHL);
            GetColorsForSeverity(hipRSev, out Color bHR, out Color eHR);
            GetColorsForSeverity(kneeLSev, out Color bKL, out Color eKL);
            GetColorsForSeverity(kneeRSev, out Color bKR, out Color eKR);

            ApplyColorToGroup(_hipLMats, bHL, eHL);
            ApplyColorToGroup(_hipRMats, bHR, eHR);
            ApplyColorToGroup(_kneeLMats, bKL, eKL);
            ApplyColorToGroup(_kneeRMats, bKR, eKR);
        }

        private static void ApplyColorToGroup(List<Material> mats, Color baseCol, Color emissiveCol)
        {
            for (int i = 0; i < mats.Count; i++)
            {
                Material m = mats[i];
                if (m == null) continue;
                if (m.HasProperty(BaseColorId)) m.SetColor(BaseColorId, baseCol);
                if (m.HasProperty(ColorId)) m.SetColor(ColorId, baseCol);
                if (m.HasProperty(EmissionColorId)) m.SetColor(EmissionColorId, emissiveCol);
            }
        }

        private ExoScenario CurrentScenario =>
            (_bundle != null && _bundle.scenarios != null && _scenarioIndex >= 0 && _scenarioIndex < _bundle.scenarios.Length)
                ? _bundle.scenarios[_scenarioIndex]
                : null;

        private void EnsureGuiStyles()
        {
            if (_panelBgTex == null)
            {
                _panelBgTex = new Texture2D(1, 1);
                _panelBgTex.SetPixel(0, 0, new Color(0.04f, 0.068f, 0.125f, 0.92f));
                _panelBgTex.Apply();
            }
            if (_panelStyle == null)
            {
                _panelStyle = new GUIStyle(GUI.skin.box)
                {
                    padding = new RectOffset(14, 14, 12, 12)
                };
                _panelStyle.normal.background = _panelBgTex;
            }
            if (_titleStyle == null)
            {
                _titleStyle = new GUIStyle(GUI.skin.label)
                {
                    fontSize = 17,
                    fontStyle = FontStyle.Bold
                };
                _titleStyle.normal.textColor = new Color(0.133f, 0.827f, 0.933f, 1f);
            }
            if (_labelStyle == null)
            {
                _labelStyle = new GUIStyle(GUI.skin.label)
                {
                    fontSize = 13,
                    wordWrap = true
                };
                _labelStyle.normal.textColor = new Color(0.92f, 0.95f, 0.99f, 1f);
            }
            if (_boldStyle == null)
            {
                _boldStyle = new GUIStyle(_labelStyle)
                {
                    fontStyle = FontStyle.Bold
                };
            }
            if (_pillStyle == null)
            {
                _pillStyle = new GUIStyle(GUI.skin.label)
                {
                    fontSize = 13,
                    fontStyle = FontStyle.Bold,
                    wordWrap = true
                };
            }
            if (_buttonStyle == null)
            {
                _buttonStyle = new GUIStyle(GUI.skin.button)
                {
                    fontSize = 12,
                    fontStyle = FontStyle.Bold,
                    padding = new RectOffset(8, 8, 5, 5)
                };
            }
        }

        private void OnGUI()
        {
            float scale = Mathf.Clamp(Screen.height / 780f, 1.0f, 2.5f) * hudScale;
            Matrix4x4 prevMatrix = GUI.matrix;
            GUI.matrix = Matrix4x4.TRS(Vector3.zero, Quaternion.identity, new Vector3(scale, scale, 1f));

            float virtualW = Screen.width / scale;
            float virtualH = Screen.height / scale;

            EnsureGuiStyles();

            if (!_showHud)
            {
                if (GUI.Button(new Rect(14, 14, 145, 34), "Show HUD (H)", _buttonStyle))
                {
                    _showHud = true;
                }
                _leftPanelScreenRect = Rect.zero;
                _rightPanelScreenRect = Rect.zero;
                GUI.matrix = prevMatrix;
                return;
            }

            DrawLeftControlPanel(virtualW, virtualH, scale);
            DrawRightTelemetryPanel(virtualW, virtualH, scale);

            GUI.matrix = prevMatrix;
        }

        private void DrawLeftControlPanel(float virtualW, float virtualH, float scale)
        {
            float w = Mathf.Min(435f, virtualW * 0.42f);
            float h = Mathf.Min(700f, virtualH - 28f);
            Rect area = new Rect(14, 14, w, h);
            _leftPanelScreenRect = new Rect(area.x * scale, area.y * scale, area.width * scale, area.height * scale);

            GUILayout.BeginArea(area, _panelStyle);
            _leftScroll = GUILayout.BeginScrollView(_leftScroll);

            GUILayout.BeginHorizontal();
            GUILayout.Label("Exoskeleton — Gait Lab Twin", _titleStyle);
            if (GUILayout.Button("Hide (H)", _buttonStyle, GUILayout.Width(80))) _showHud = false;
            GUILayout.EndHorizontal();

            Color provCol = _curProvenance == "measured"
                ? new Color(0.2f, 0.9f, 0.55f)
                : new Color(0.98f, 0.75f, 0.2f);
            _pillStyle.normal.textColor = provCol;
            string effProv = _tripState == TripState.Ragdoll
                ? "SIMULATED_PHYSICS"
                : (_tripState != TripState.None ? "SIMULATED_INTERACTION" : _curProvenance.ToUpperInvariant());
            GUILayout.Label($"PROVENANCE: {effProv}  |  {_curAngleDomain}", _pillStyle);
            GUILayout.Label("Decision-Support Only — Clinician Sign-Off Required", _labelStyle);

            if (HasMqttClient)
            {
                GUILayout.Space(5);
                GUILayout.BeginHorizontal();
                GUI.backgroundColor = !IsLiveMqttMode ? nominalColor : Color.gray;
                if (GUILayout.Button("Offline Replay", _buttonStyle)) SetLiveMqttMode(false);
                GUI.backgroundColor = IsLiveMqttMode ? new Color(0.2f, 0.85f, 0.5f) : Color.gray;
                if (GUILayout.Button("Live MQTT", _buttonStyle)) SetLiveMqttMode(true);
                GUI.backgroundColor = Color.white;
                GUILayout.EndHorizontal();

                string mqttStatus = _mqttStatusProvider != null ? _mqttStatusProvider() : MqttConnectionStatus;
                if (IsLiveMqttMode)
                {
                    _pillStyle.normal.textColor = MqttIsConnected
                        ? new Color(0.2f, 0.92f, 0.55f)
                        : (mqttStatus.StartsWith("Connect") ? warningColor : criticalColor);
                    string dot = MqttIsConnected ? "● CONNECTED" : "● " + mqttStatus.ToUpperInvariant();
                    GUILayout.Label($"MQTT: {dot} ({MqttBrokerLabel})", _pillStyle);
                    GUILayout.Label($"Topic: {MqttTopicLabel}", _labelStyle);
                    if (!string.IsNullOrEmpty(MqttSniffSummary))
                    {
                        _pillStyle.normal.textColor = nominalColor;
                        GUILayout.Label(MqttSniffSummary, _pillStyle);
                    }
                    if (!string.IsNullOrEmpty(MqttLastError))
                    {
                        _pillStyle.normal.textColor = criticalColor;
                        GUILayout.Label($"MQTT Note: {MqttLastError}", _pillStyle);
                    }
                    if (GUILayout.Button("Reconnect MQTT", _buttonStyle))
                    {
                        OnMqttReconnectRequested?.Invoke();
                    }
                }
            }

            GUILayout.Space(6);

            if (!IsLiveMqttMode)
            {
                if (!string.IsNullOrEmpty(_loadError))
                {
                    _pillStyle.normal.textColor = criticalColor;
                    GUILayout.Label(_loadError, _pillStyle);
                }
                else if (_bundle != null && _bundle.scenarios != null)
                {
                    GUILayout.Label("Offline 50 Hz Scenarios (AI 1 + AI 4):", _boldStyle);
                    for (int i = 0; i < _bundle.scenarios.Length; i++)
                    {
                        GUI.backgroundColor = (i == _scenarioIndex) ? nominalColor : Color.white;
                        if (GUILayout.Button(_bundle.scenarios[i].label, _buttonStyle))
                        {
                            SelectScenario(i);
                        }
                    }
                    GUI.backgroundColor = Color.white;

                    ExoScenario sc = CurrentScenario;
                    if (sc != null && sc.frames != null && sc.frames.Length > 0)
                    {
                        GUILayout.Space(6);
                        GUILayout.BeginHorizontal();
                        if (GUILayout.Button(_isPlaying ? "Pause" : "Play", _buttonStyle, GUILayout.Width(68)))
                        {
                            if (_tripState == TripState.Ragdoll || _tripState == TripState.PreFall) RecoverFromTrip();
                            else _isPlaying = !_isPlaying;
                        }
                        if (GUILayout.Button("0.25x", _buttonStyle, GUILayout.Width(52))) playbackSpeed = 0.25f;
                        if (GUILayout.Button("0.5x", _buttonStyle, GUILayout.Width(48))) playbackSpeed = 0.5f;
                        if (GUILayout.Button("1x", _buttonStyle, GUILayout.Width(38))) playbackSpeed = 1.0f;
                        if (GUILayout.Button("Reset Cam", _buttonStyle)) ResetCamera();
                        GUILayout.EndHorizontal();

                        ExoFrame cur = sc.frames[Mathf.Clamp(_frameIndex, 0, sc.frames.Length - 1)];
                        GUILayout.Label($"Frame {_frameIndex + 1}/{sc.frames.Length} | t={cur.t:F2}s | Dist={transform.position.z:F2}m", _labelStyle);

                        float newIdx = GUILayout.HorizontalSlider(_frameIndex, 0, sc.frames.Length - 1);
                        int rounded = Mathf.RoundToInt(newIdx);
                        if (rounded != _frameIndex && _tripState != TripState.Ragdoll && _tripState != TripState.Restoring)
                        {
                            _frameIndex = rounded;
                            _hasPrevRelFeet = false;
                            ApplyCurrentOfflineFrame();
                        }
                    }
                }
            }
            else
            {
                string pidLabel = string.IsNullOrEmpty(_curPatientId) ? "LIVE" : _curPatientId;
                string sidLabel = string.IsNullOrEmpty(_curSessionId) ? "MQTT" : _curSessionId;
                GUILayout.Label($"Live Session: {pidLabel} / {sidLabel}", _boldStyle);
                GUILayout.Label($"Live Frames: {_liveFrameCount} | Buffer: {_liveBuffer.Count} | t={_livePlaybackTime:F2}s | Dist={transform.position.z:F2}m", _labelStyle);
                if (_isLiveStreamStale)
                {
                    _pillStyle.normal.textColor = warningColor;
                    GUILayout.Label($"STREAM STALE — No MQTT frames for >{liveStaleTimeoutSeconds:F1}s", _pillStyle);
                }
                if (GUILayout.Button("Reset Camera", _buttonStyle)) ResetCamera();
            }

            // Physics & Perturbations Section
            GUILayout.Space(8);
            GUILayout.Label("Physics & Perturbations:", _boldStyle);

            GUILayout.BeginHorizontal();
            GUI.backgroundColor = warningColor;
            if (GUILayout.Button("Low Obstacle (T)", _buttonStyle)) SpawnObstacleAhead(severe: false);
            GUI.backgroundColor = criticalColor;
            if (GUILayout.Button("Trip Block", _buttonStyle)) SpawnObstacleAhead(severe: true);
            GUI.backgroundColor = Color.white;
            GUILayout.EndHorizontal();

            GUILayout.BeginHorizontal();
            if (GUILayout.Button("Trip Now (Y)", _buttonStyle)) TriggerManualTrip();
            if (GUILayout.Button("Push (P)", _buttonStyle)) TriggerPushPerturbation();
            GUI.backgroundColor = _tripState != TripState.None ? new Color(0.2f, 0.85f, 0.5f) : Color.white;
            if (GUILayout.Button("Recover (R)", _buttonStyle)) RecoverFromTrip();
            GUI.backgroundColor = Color.white;
            GUILayout.EndHorizontal();

            GUILayout.BeginHorizontal();
            if (GUILayout.Button($"Fall Response: {fallResponse}", _buttonStyle)) CycleFallResponse();
            if (GUILayout.Button($"Cam (V): {cameraPreset}", _buttonStyle)) CycleCameraPreset();
            GUILayout.EndHorizontal();

            GUILayout.BeginHorizontal();
            if (GUILayout.Button(clickPlacesSevereObstacle ? "Floor Click: High Trip" : "Floor Click: Low Stumble", _buttonStyle))
            {
                clickPlacesSevereObstacle = !clickPlacesSevereObstacle;
            }
            if (GUILayout.Button("Clear (C)", _buttonStyle))
            {
                if (gaitLab != null) gaitLab.ClearObstacles();
            }
            GUILayout.EndHorizontal();

            GUILayout.BeginHorizontal();
            GUI.backgroundColor = enableForwardWalking ? new Color(0.2f, 0.85f, 0.5f) : nominalColor;
            if (GUILayout.Button(enableForwardWalking ? "Mode: Walk Forward" : "Mode: In-Place", _buttonStyle))
            {
                enableForwardWalking = !enableForwardWalking;
                _hasPrevRelFeet = false;
            }
            GUI.backgroundColor = Color.white;
            if (GUILayout.Button("Reset 0 m", _buttonStyle)) ResetWalkPosition();
            GUILayout.EndHorizontal();

            GUILayout.Space(4);
            GUILayout.Label("Left-Click Floor: Obstacle | Right-Drag: Orbit | Wheel: Zoom", _labelStyle);
            GUILayout.EndScrollView();
            GUILayout.EndArea();
        }

        private void DrawRightTelemetryPanel(float virtualW, float virtualH, float scale)
        {
            float w = Mathf.Min(420f, virtualW * 0.42f);
            float h = Mathf.Min(650f, virtualH - 28f);
            float x = virtualW - w - 14f;
            Rect area = new Rect(x, 14, w, h);
            _rightPanelScreenRect = new Rect(area.x * scale, area.y * scale, area.width * scale, area.height * scale);

            GUILayout.BeginArea(area, _panelStyle);
            _rightScroll = GUILayout.BeginScrollView(_rightScroll);

            Color statusCol = _curSeverity == AlertSeverity.Critical
                ? criticalColor
                : (_curSeverity == AlertSeverity.Warning ? warningColor : nominalColor);
            _pillStyle.normal.textColor = statusCol;
            GUILayout.Label($"STATUS: {_curSeverity.ToString().ToUpperInvariant()}  (device_limits.yaml)", _pillStyle);

            if (!string.IsNullOrEmpty(_tripStatusMessage))
            {
                _pillStyle.normal.textColor = (_tripState == TripState.Ragdoll || _tripState == TripState.PreFall) ? criticalColor : warningColor;
                GUILayout.Label(_tripStatusMessage, _pillStyle);
            }

            GUILayout.Space(6);
            GUILayout.Label("Robot Actuator Angles (Not Anatomical):", _boldStyle);
            GUILayout.Label($"  Hip L:  {_curHipL,6:F1}°     Hip R:  {_curHipR,6:F1}°", _labelStyle);
            GUILayout.Label($"  Knee L: {_curKneeL,6:F1}°     Knee R: {_curKneeR,6:F1}°", _labelStyle);

            GUILayout.Space(6);
            ExoScenario sc = IsLiveMqttMode ? null : CurrentScenario;
            float tempLim = GetTempLimit(sc);
            float currLim = GetCurrentLimit(sc);
            GUILayout.Label("Actuator Hardware (Simulated Demo Limits):", _boldStyle);
            GUILayout.Label($"  Motor Temp:    {_curTempC:F1} °C  (Limit: {tempLim:F0} °C)", _labelStyle);
            GUILayout.Label($"  Motor Current: {_curCurrentA:F1} A   (Limit: {currLim:F0} A)", _labelStyle);
            GUILayout.Label($"  Error Code:    {_curErrorCode}", _labelStyle);

            if (_curJointHealth != null && _curJointHealth.HasAny)
            {
                GUILayout.Space(6);
                string basisLabel = string.Equals(_curJointHealth.basis, "per_joint", StringComparison.OrdinalIgnoreCase)
                    ? "Per-Joint Telemetry"
                    : "Shared Device Health";
                GUILayout.Label($"AI 3 Hardware Health ({basisLabel}):", _boldStyle);
                string hl = _curJointHealth.hip_l != null ? $"{_curJointHealth.hip_l.score:F0}%" : "--";
                string hr = _curJointHealth.hip_r != null ? $"{_curJointHealth.hip_r.score:F0}%" : "--";
                string kl = _curJointHealth.knee_l != null ? $"{_curJointHealth.knee_l.score:F0}%" : "--";
                string kr = _curJointHealth.knee_r != null ? $"{_curJointHealth.knee_r.score:F0}%" : "--";
                GUILayout.Label($"  Hip L:  {hl,5}     Hip R:  {hr,5}", _labelStyle);
                GUILayout.Label($"  Knee L: {kl,5}     Knee R: {kr,5}", _labelStyle);
            }

            if (_hasBalanceOutcome)
            {
                GUILayout.Space(6);
                GUILayout.Label("Balance Model (SIMULATED — inverted pendulum/XCoM):", _boldStyle);
                string outcomeTxt = _balanceOutcome.willFall ? $"FALL (onset {_balanceOutcome.fallOnsetTime:F2} s)" : "RECOVER";
                GUILayout.Label($"  Outcome:    {outcomeTxt}", _labelStyle);
                GUILayout.Label($"  Peak Pitch: {_balanceOutcome.peakPitchDeg:F1}°", _labelStyle);
                GUILayout.Label($"  XCoM @Step: {_balanceOutcome.xcomAtStepM:F2} m (Max Step: {balance.maxStepLengthM:F2} m)", _labelStyle);
            }

            if (_ragdoll != null && (_tripState == TripState.Ragdoll || _tripState == TripState.Restoring))
            {
                GUILayout.Space(6);
                GUILayout.Label("Fall Event (SIMULATED_PHYSICS):", _boldStyle);
                GUILayout.Label($"  First Contact: {_ragdoll.FirstContactSegment} ({_ragdoll.TimeToFirstContact:F2} s)", _labelStyle);
                GUILayout.Label($"  Peak Impact:   {_ragdoll.PeakImpactSpeed:F2} m/s", _labelStyle);
                GUILayout.Label($"  Trunk Impact:  {_ragdoll.TrunkImpactSpeed:F2} m/s", _labelStyle);
                if (_ragdoll.TrunkImpactSpeed > 2.0f)
                {
                    _pillStyle.normal.textColor = criticalColor;
                    GUILayout.Label("  Trunk impact >2.0 m/s — clinician review", _pillStyle);
                }
            }

            if (!IsLiveMqttMode && sc != null && sc.gait_summary != null)
            {
                GUILayout.Space(6);
                GUILayout.Label("AI 1 Gait Summary (PROVENANCE: CALCULATED):", _boldStyle);
                GUILayout.Label($"  Cadence:   {sc.gait_summary.cadence_steps_min:F1} steps/min", _labelStyle);
                GUILayout.Label($"  Stance L/R:{sc.gait_summary.stance_pct_l:F1}% / {sc.gait_summary.stance_pct_r:F1}%", _labelStyle);
                GUILayout.Label($"  Symmetry:  {sc.gait_summary.symmetry_index:F1}% (Limit: {GetAsymLimit(sc):F0}%)", _labelStyle);
                GUILayout.Label($"  ROM Hip/Knee: {sc.gait_summary.hip_rom_deg:F1}° / {sc.gait_summary.knee_rom_deg:F1}°", _labelStyle);
                GUILayout.Label($"  Fatigue Drop: {sc.gait_summary.fatigue_drop_pct:F1}%", _labelStyle);

                GUILayout.Space(6);
                GUILayout.Label("AI 4 Clinical & Hardware Alerts:", _boldStyle);
                if (sc.alerts == null || sc.alerts.Length == 0)
                {
                    GUILayout.Label("  None (All parameters within demo bounds)", _labelStyle);
                }
                else
                {
                    int maxShow = Mathf.Min(sc.alerts.Length, 3);
                    for (int i = 0; i < maxShow; i++)
                    {
                        ExoAlert a = sc.alerts[i];
                        GUILayout.Label($"  [{a.severity.ToUpperInvariant()}] {a.id}: {a.reason}", _labelStyle);
                    }
                }
            }
            else if (IsLiveMqttMode)
            {
                GUILayout.Space(6);
                GUILayout.Label("Live AI 1 Flags:", _boldStyle);
                GUILayout.Label($"  Asymmetry >15%: {_curAsymFlag}", _labelStyle);
                GUILayout.Label($"  Fatigue >15%:   {_curFatigueFlag}", _labelStyle);

                GUILayout.Space(6);
                GUILayout.Label("AI 4 Clinical & Hardware Alerts:", _boldStyle);
                if (_curLiveAlerts == null || _curLiveAlerts.Length == 0)
                {
                    GUILayout.Label("  None (All parameters within demo bounds)", _labelStyle);
                }
                else
                {
                    int maxShow = Mathf.Min(_curLiveAlerts.Length, 3);
                    for (int i = 0; i < maxShow; i++)
                    {
                        ExoAlert a = _curLiveAlerts[i];
                        GUILayout.Label($"  [{a.severity.ToUpperInvariant()}] {a.id}: {a.reason}", _labelStyle);
                    }
                }
            }

            GUILayout.Space(6);
            GUILayout.Label("Decision-Support Only | Clinician Sign-Off Required", _labelStyle);

            GUILayout.EndScrollView();
            GUILayout.EndArea();
        }
    }

    [Serializable]
    public class ExoReplayBundle
    {
        public string schema_version;
        public string provenance;
        public bool requires_clinician_signoff;
        public ExoScenario[] scenarios;
    }

    [Serializable]
    public class ExoScenario
    {
        public string scenario_id;
        public string label;
        public string patient_id;
        public string session_id;
        public float sampling_hz;
        public string provenance;
        public string angle_domain;
        public bool requires_clinician_signoff;
        public ExoThresholds thresholds;
        public ExoGaitSummary gait_summary;
        public ExoJointHealthSet joint_health;
        public ExoAlert[] alerts;
        public ExoFrame[] frames;
    }

    [Serializable]
    public class ExoJointHealthEntry
    {
        public float score;
        public string status;
        public string basis;
    }

    [Serializable]
    public class ExoJointHealthSet
    {
        public string basis;
        public ExoJointHealthEntry hip_l;
        public ExoJointHealthEntry hip_r;
        public ExoJointHealthEntry knee_l;
        public ExoJointHealthEntry knee_r;

        public bool HasAny => hip_l != null || hip_r != null || knee_l != null || knee_r != null;
    }

    public struct LiveTelemetryFrame
    {
        public float timestampSec;
        public bool hasTimestamp;
        public float hipL;
        public float hipR;
        public float kneeL;
        public float kneeR;
        public float motorTempC;
        public float motorCurrentA;
        public string errorCode;
        public bool asymFlag;
        public bool fatigueFlag;
        public string provenance;
        public string angleDomain;
        public string patientId;
        public string sessionId;
        public string alertLevel;
        public ExoAlert[] alerts;
        public ExoJointHealthSet jointHealth;
    }

    [Serializable]
    public class ExoThresholds
    {
        public float motor_temp_max_c;
        public float motor_current_peak_a;
        public float gait_asymmetry_max_pct;
        public string threshold_provenance;
    }

    [Serializable]
    public class ExoGaitSummary
    {
        public float cadence_steps_min;
        public float stance_pct_l;
        public float stance_pct_r;
        public float symmetry_index;
        public float hip_rom_deg;
        public float knee_rom_deg;
        public float peak_knee_ang_vel_deg_s;
        public float fatigue_drop_pct;
        public string segmentation_method;
    }

    [Serializable]
    public class ExoAlert
    {
        public string id;
        public string severity;
        public string title;
        public string reason;
        public string recommendation;
    }

    [Serializable]
    public class ExoFrame
    {
        public float t;
        public float hip_l;
        public float hip_r;
        public float knee_l;
        public float knee_r;
        public float motor_temp_c;
        public float motor_current_a;
        public string error_code;
        public bool asym_flag;
        public bool thermal_flag;
        public string alert_level;
    }
}
