using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Globalization;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
#if !UNITY_WEBGL || UNITY_EDITOR
using MQTTnet;
using MQTTnet.Client;
#endif
using UnityEngine;

namespace CosmosBionics.DigitalTwin
{
    /// <summary>
    /// 50 Hz MQTT Telemetry Receiver using MQTTnet 4.3.7.1207.
    /// Marshals incoming async MQTTnet messages onto the Unity main thread via ConcurrentQueue,
    /// supports # wildcard topic sniffing, and maps configurable JSON keys into ExoTelemetryPlayer.
    /// </summary>
    [RequireComponent(typeof(ExoTelemetryPlayer))]
    public class MqttTelemetryClient : MonoBehaviour
    {
        [Header("Broker Connection")]
        public string brokerHost = "127.0.0.1";
        public int brokerPort = 1883;
        public string topic = "cosmos/exo/telemetry";
        public string clientIdPrefix = "CosmosUnityTwin";
        public string username = "";
        public string password = "";
        public bool autoConnectOnStart = false;
        public bool autoReconnect = true;
        [Min(1f)]
        public float reconnectDelaySeconds = 3f;

        [Header("Topic Sniffer Debug (# Wildcard)")]
        [Tooltip("Subscribes to '#' (all broker topics) and logs discovered topics + JSON keys to Console and HUD.")]
        public bool debugSniffAllTopics = false;
        [Tooltip("Minimum seconds between Console logs for the same topic while sniffing at 50 Hz (0 = log every message).")]
        [Min(0f)]
        public float sniffLogIntervalSeconds = 0.5f;

        [Header("Motion Smoothing")]
        [Tooltip("Smooth incoming angle updates using Mathf.LerpAngle.")]
        public bool enableSmoothing = true;
        [Range(0.05f, 1.0f)]
        public float smoothingFactor = 0.45f;

        [Header("Flexible JSON Key Mapper (Default: unity_bridge.py schema)")]
        [Tooltip("Supports flat keys ('hip_l') or dot-paths ('angles.hip_l').")]
        public string hipLKey = "hip_l";
        public string hipRKey = "hip_r";
        public string kneeLKey = "knee_l";
        public string kneeRKey = "knee_r";
        public string tempKey = "motor_temp_c";
        public string currentKey = "motor_current_a";
        public string errorKey = "error_code";
        public string asymFlagKey = "asym_flag";
        public string fatigueFlagKey = "fatigue_flag";
        public string provenanceKey = "provenance";
        public string angleDomainKey = "angle_domain";
        public string timestampKey = "t";
        public string patientIdKey = "patient_id";
        public string sessionIdKey = "session_id";
        public string alertLevelKey = "alert_level";

        [Header("Default Provenance When Omitted in Live JSON")]
        public string defaultLiveProvenance = "measured";
        public string defaultLiveAngleDomain = "robot_actuator";

        private struct IncomingMqttMessage
        {
            public string Topic;
            public string Payload;
        }

        private ExoTelemetryPlayer _player;
#if !UNITY_WEBGL || UNITY_EDITOR
        private IMqttClient _mqttClient;
        private CancellationTokenSource _cts;
#endif
        private readonly ConcurrentQueue<IncomingMqttMessage> _messageQueue = new ConcurrentQueue<IncomingMqttMessage>();
        private readonly Dictionary<string, float> _lastSniffLogTime = new Dictionary<string, float>();
        private readonly HashSet<string> _discoveredTopics = new HashSet<string>();

        private volatile bool _isConnecting;
        private volatile bool _isQuitting;
        private volatile string _statusText = "Disconnected";
        private volatile string _lastErrorText = "";
        private float _nextReconnectTime;
        private bool _appliedSniffState;
        private string _appliedHost;
        private int _appliedPort;
        private string _appliedTopic;

        private void Awake()
        {
            _player = GetComponent<ExoTelemetryPlayer>();
            _player.RegisterMqttClient(() => _statusText);
            _player.OnMqttReconnectRequested += HandleReconnectRequested;
            _player.OnLiveModeToggled += HandleLiveModeToggled;
            SyncHudLabels();
        }

        private void Start()
        {
            if (autoConnectOnStart && _player != null && _player.IsLiveMqttMode)
            {
                _ = ConnectAndSubscribeAsync();
            }
        }

        private void OnValidate()
        {
            if (_player != null)
            {
                SyncHudLabels();
            }
        }

        private void Update()
        {
            SyncHudLabels();

#if !UNITY_WEBGL || UNITY_EDITOR
            // Reconnect automatically if Inspector broker/topic/sniffer settings changed during Play mode
            if (Application.isPlaying && SettingsChanged())
            {
                _nextReconnectTime = 0f;
                if (_mqttClient != null && _mqttClient.IsConnected)
                {
                    _ = ConnectAndSubscribeAsync();
                }
            }

            if (autoReconnect && !_isQuitting && !_isConnecting && (_mqttClient == null || !_mqttClient.IsConnected))
            {
                if (_player.IsLiveMqttMode)
                {
                    if (Time.unscaledTime >= _nextReconnectTime)
                    {
                        _nextReconnectTime = Time.unscaledTime + reconnectDelaySeconds;
                        _ = ConnectAndSubscribeAsync();
                    }
                }
            }

            DrainMessageQueue();
#endif
        }

        private void OnApplicationQuit()
        {
            CleanupClient();
        }

        private void OnDestroy()
        {
            if (_player != null)
            {
                _player.OnMqttReconnectRequested -= HandleReconnectRequested;
                _player.OnLiveModeToggled -= HandleLiveModeToggled;
            }
            CleanupClient();
        }

        private void HandleLiveModeToggled(bool live)
        {
#if !UNITY_WEBGL || UNITY_EDITOR
            if (live && (_mqttClient == null || !_mqttClient.IsConnected) && !_isConnecting)
            {
                _ = ConnectAndSubscribeAsync();
            }
            else if (!live)
            {
                _lastErrorText = "";
            }
#else
            if (live)
            {
                _statusText = "WebGL Offline";
                _lastErrorText = "Raw TCP MQTT is unsupported in WebGL browsers; use Offline Replay.";
            }
            else
            {
                _lastErrorText = "";
            }
#endif
        }

        private void HandleReconnectRequested()
        {
            _lastErrorText = "";
            _ = ConnectAndSubscribeAsync();
        }

        private bool SettingsChanged()
        {
            return _appliedSniffState != debugSniffAllTopics
                || !string.Equals(_appliedHost, brokerHost, StringComparison.Ordinal)
                || _appliedPort != brokerPort
                || !string.Equals(_appliedTopic, topic, StringComparison.Ordinal);
        }

        private void SyncHudLabels()
        {
            if (_player == null) return;
            _player.MqttBrokerLabel = $"{brokerHost}:{brokerPort}";
            _player.MqttTopicLabel = debugSniffAllTopics ? "# (Sniffer Active)" : topic;
            _player.MqttConnectionStatus = _statusText;
#if !UNITY_WEBGL || UNITY_EDITOR
            _player.MqttIsConnected = _mqttClient != null && _mqttClient.IsConnected;
#else
            _player.MqttIsConnected = false;
#endif
            _player.MqttLastError = _lastErrorText;
        }

        public async Task ConnectAndSubscribeAsync()
        {
#if UNITY_WEBGL && !UNITY_EDITOR
            _statusText = "WebGL Offline";
            _lastErrorText = "Raw TCP MQTT is unsupported in WebGL browsers.";
            await Task.CompletedTask;
#else
            if (_isQuitting || _isConnecting) return;
            _isConnecting = true;
            _statusText = "Connecting...";
            _lastErrorText = "";

            string targetHost = string.IsNullOrWhiteSpace(brokerHost) ? "127.0.0.1" : brokerHost.Trim();
            int targetPort = brokerPort > 0 ? brokerPort : 1883;
            string targetTopic = string.IsNullOrWhiteSpace(topic) ? "cosmos/exo/telemetry" : topic.Trim();
            bool sniff = debugSniffAllTopics;
            string subTopic = sniff ? "#" : targetTopic;

            _appliedHost = brokerHost;
            _appliedPort = brokerPort;
            _appliedTopic = topic;
            _appliedSniffState = sniff;

            try
            {
                _cts?.Cancel();
                _cts?.Dispose();
                _cts = new CancellationTokenSource();
                CancellationToken ct = _cts.Token;

                if (_mqttClient != null)
                {
                    _mqttClient.ApplicationMessageReceivedAsync -= OnApplicationMessageReceivedAsync;
                    _mqttClient.DisconnectedAsync -= OnDisconnectedAsync;
                    if (_mqttClient.IsConnected)
                    {
                        await _mqttClient.DisconnectAsync(new MqttClientDisconnectOptions(), ct);
                    }
                    _mqttClient.Dispose();
                    _mqttClient = null;
                }

                var factory = new MqttFactory();
                _mqttClient = factory.CreateMqttClient();
                _mqttClient.ApplicationMessageReceivedAsync += OnApplicationMessageReceivedAsync;
                _mqttClient.DisconnectedAsync += OnDisconnectedAsync;

                string clientId = $"{clientIdPrefix}_{Guid.NewGuid().ToString("N").Substring(0, 6)}";
                var optionsBuilder = new MqttClientOptionsBuilder()
                    .WithTcpServer(targetHost, targetPort)
                    .WithClientId(clientId)
                    .WithCleanSession();

                if (!string.IsNullOrEmpty(username))
                {
                    optionsBuilder.WithCredentials(username, password ?? "");
                }

                await _mqttClient.ConnectAsync(optionsBuilder.Build(), ct);

                var subscribeOptions = new MqttClientSubscribeOptionsBuilder()
                    .WithTopicFilter(f => f.WithTopic(subTopic))
                    .Build();

                await _mqttClient.SubscribeAsync(subscribeOptions, ct);

                _statusText = "Connected";
                _lastErrorText = "";
                Debug.Log($"[MqttTelemetryClient] Connected to {targetHost}:{targetPort} and subscribed to '{subTopic}'.");
            }
            catch (OperationCanceledException)
            {
                _statusText = "Disconnected";
            }
            catch (Exception ex)
            {
                _statusText = "Disconnected";
                _lastErrorText = ex.Message;
                _nextReconnectTime = Time.unscaledTime + reconnectDelaySeconds;
                Debug.LogWarning($"[MqttTelemetryClient] Connection failed ({targetHost}:{targetPort}): {ex.Message}");
            }
            finally
            {
                _isConnecting = false;
            }
#endif
        }

#if !UNITY_WEBGL || UNITY_EDITOR
        private Task OnApplicationMessageReceivedAsync(MqttApplicationMessageReceivedEventArgs e)
        {
            if (_isQuitting || e?.ApplicationMessage == null)
            {
                return Task.CompletedTask;
            }

            ArraySegment<byte> seg = e.ApplicationMessage.PayloadSegment;
            if (seg.Array == null || seg.Count == 0)
            {
                return Task.CompletedTask;
            }

            string payload = Encoding.UTF8.GetString(seg.Array, seg.Offset, seg.Count);
            while (_messageQueue.Count > 256 && _messageQueue.TryDequeue(out _))
            {
            }

            _messageQueue.Enqueue(new IncomingMqttMessage
            {
                Topic = e.ApplicationMessage.Topic ?? "",
                Payload = payload
            });

            return Task.CompletedTask;
        }

        private Task OnDisconnectedAsync(MqttClientDisconnectedEventArgs e)
        {
            if (!_isQuitting)
            {
                _statusText = "Disconnected";
                if (e?.Exception != null)
                {
                    _lastErrorText = e.Exception.Message;
                }
            }
            return Task.CompletedTask;
        }

        private void DrainMessageQueue()
        {
            while (_messageQueue.TryDequeue(out IncomingMqttMessage msg))
            {
                if (debugSniffAllTopics)
                {
                    LogSniffedMessage(msg);
                }

                if ((!debugSniffAllTopics || TopicMatchesFilter(msg.Topic, topic)) &&
                    _player != null && _player.IsLiveMqttMode)
                {
                    ApplyJsonTelemetry(msg.Payload);
                }
            }
        }

        private void LogSniffedMessage(IncomingMqttMessage msg)
        {
            bool isNewTopic = _discoveredTopics.Add(msg.Topic);
            float now = Time.unscaledTime;
            bool intervalElapsed = !_lastSniffLogTime.TryGetValue(msg.Topic, out float lastT) || (now - lastT) >= sniffLogIntervalSeconds;

            if (!isNewTopic && !intervalElapsed)
            {
                return;
            }

            _lastSniffLogTime[msg.Topic] = now;
            List<string> keys = SimpleJsonParser.ExtractKeys(msg.Payload);
            string keySummary = keys.Count > 0 ? string.Join(", ", keys) : "(non-object JSON)";
            string preview = msg.Payload.Length > 260 ? msg.Payload.Substring(0, 260) + "..." : msg.Payload;

            Debug.Log($"[MQTT Sniffer] Topic='{msg.Topic}' | Keys=[{keySummary}] | Payload={preview}");
            if (_player != null)
            {
                _player.MqttSniffSummary = $"Sniffed '{msg.Topic}' | Keys: {keySummary}";
            }
        }

        private void ApplyJsonTelemetry(string json)
        {
            try
            {
                Dictionary<string, string> flat = SimpleJsonParser.Flatten(json);
                if (flat.Count == 0) return;

                float hipL = GetFloat(flat, hipLKey, 0f);
                float hipR = GetFloat(flat, hipRKey, 0f);
                float kneeL = GetFloat(flat, kneeLKey, 0f);
                float kneeR = GetFloat(flat, kneeRKey, 0f);
                float tempC = GetFloat(flat, tempKey, 38f);
                float currA = GetFloat(flat, currentKey, 4.5f);
                string err = GetString(flat, errorKey, "NONE");

                bool asymFlag = GetBool(flat, asymFlagKey, false);
                if (!asymFlag && TryGetFloat(flat, "symmetry_index", out float sym))
                {
                    asymFlag = sym > _player.defaultAsymMaxPct;
                }

                bool fatigueFlag = GetBool(flat, fatigueFlagKey, false);
                if (!fatigueFlag && TryGetFloat(flat, "fatigue_drop_pct", out float fat))
                {
                    fatigueFlag = fat > _player.defaultFatigueMaxPct;
                }

                string prov = GetString(flat, provenanceKey, defaultLiveProvenance);
                string dom = GetString(flat, angleDomainKey, defaultLiveAngleDomain);
                string pid = GetString(flat, patientIdKey, "");
                string sid = GetString(flat, sessionIdKey, "");
                string alertLvl = GetString(flat, alertLevelKey, "");

                bool hasTs = TryGetFloat(flat, timestampKey, out float ts) || TryGetFloat(flat, "timestamp_sec", out ts);

                ExoAlert[] parsedAlerts = null;
                ExoJointHealthSet parsedJointHealth = null;
                try
                {
                    var env = JsonUtility.FromJson<MqttRichEnvelope>(json);
                    if (env != null)
                    {
                        parsedAlerts = env.alerts;
                        if (env.joint_health != null && env.joint_health.HasAny)
                        {
                            parsedJointHealth = env.joint_health;
                        }
                    }
                }
                catch
                {
                }

                _player.EnqueueLiveFrame(new LiveTelemetryFrame
                {
                    hasTimestamp = hasTs,
                    timestampSec = hasTs ? ts : 0f,
                    hipL = hipL,
                    hipR = hipR,
                    kneeL = kneeL,
                    kneeR = kneeR,
                    motorTempC = tempC,
                    motorCurrentA = currA,
                    errorCode = err,
                    asymFlag = asymFlag,
                    fatigueFlag = fatigueFlag,
                    provenance = prov,
                    angleDomain = dom,
                    patientId = pid,
                    sessionId = sid,
                    alertLevel = alertLvl,
                    alerts = parsedAlerts,
                    jointHealth = parsedJointHealth
                });
            }
            catch (Exception ex)
            {
                _lastErrorText = $"JSON map error: {ex.Message}";
            }
        }

        private static bool TopicMatchesFilter(string actualTopic, string filter)
        {
            if (string.IsNullOrWhiteSpace(filter) || filter == "#") return true;
            if (string.Equals(actualTopic, filter, StringComparison.Ordinal)) return true;

            string[] topicParts = actualTopic.Split('/');
            string[] filterParts = filter.Split('/');
            for (int i = 0; i < filterParts.Length; i++)
            {
                if (filterParts[i] == "#") return true;
                if (i >= topicParts.Length) return false;
                if (filterParts[i] != "+" && !string.Equals(filterParts[i], topicParts[i], StringComparison.Ordinal))
                {
                    return false;
                }
            }
            return topicParts.Length == filterParts.Length;
        }

        private static bool TryGetValueCaseInsensitive(Dictionary<string, string> flat, string key, out string val)
        {
            val = null;
            if (string.IsNullOrWhiteSpace(key)) return false;
            if (flat.TryGetValue(key, out val)) return true;

            foreach (KeyValuePair<string, string> kv in flat)
            {
                if (string.Equals(kv.Key, key, StringComparison.OrdinalIgnoreCase))
                {
                    val = kv.Value;
                    return true;
                }
            }
            return false;
        }

        private static bool TryGetFloat(Dictionary<string, string> flat, string key, out float result)
        {
            result = 0f;
            if (!TryGetValueCaseInsensitive(flat, key, out string raw)) return false;
            return float.TryParse(raw, NumberStyles.Float, CultureInfo.InvariantCulture, out result);
        }

        private static float GetFloat(Dictionary<string, string> flat, string key, float fallback)
        {
            return TryGetFloat(flat, key, out float v) ? v : fallback;
        }

        private static bool GetBool(Dictionary<string, string> flat, string key, bool fallback)
        {
            if (!TryGetValueCaseInsensitive(flat, key, out string raw)) return fallback;
            if (bool.TryParse(raw, out bool b)) return b;
            if (raw == "1") return true;
            if (raw == "0") return false;
            return fallback;
        }

        private static string GetString(Dictionary<string, string> flat, string key, string fallback)
        {
            return TryGetValueCaseInsensitive(flat, key, out string raw) && !string.IsNullOrEmpty(raw) ? raw : fallback;
        }

#endif

        private void CleanupClient()
        {
            if (_isQuitting) return;
            _isQuitting = true;

#if !UNITY_WEBGL || UNITY_EDITOR
            try
            {
                _cts?.Cancel();
            }
            catch
            {
            }

            if (_mqttClient != null)
            {
                try
                {
                    _mqttClient.ApplicationMessageReceivedAsync -= OnApplicationMessageReceivedAsync;
                    _mqttClient.DisconnectedAsync -= OnDisconnectedAsync;
                    if (_mqttClient.IsConnected)
                    {
                        IMqttClient clientRef = _mqttClient;
                        Task.Run(() => clientRef.DisconnectAsync(new MqttClientDisconnectOptions(), CancellationToken.None)).Wait(350);
                    }
                    _mqttClient.Dispose();
                }
                catch
                {
                }
                _mqttClient = null;
            }

            _cts?.Dispose();
            _cts = null;
#endif
        }

        /// <summary>
        /// Zero-dependency recursive JSON flattener supporting flat objects, nested objects ('angles.hip_l'),
        /// and unity_bridge.py single-frame or 'frames[0]' payloads.
        /// </summary>
        private static class SimpleJsonParser
        {
            public static Dictionary<string, string> Flatten(string json)
            {
                var result = new Dictionary<string, string>(StringComparer.Ordinal);
                if (string.IsNullOrWhiteSpace(json)) return result;

                int idx = 0;
                SkipWhitespace(json, ref idx);
                if (idx >= json.Length) return result;

                if (json[idx] == '{')
                {
                    ParseObject(json, ref idx, "", result);
                }
                else if (json[idx] == '[')
                {
                    ParseArray(json, ref idx, "", result);
                }
                return result;
            }

            public static List<string> ExtractKeys(string json)
            {
                Dictionary<string, string> flat = Flatten(json);
                return new List<string>(flat.Keys);
            }

            private static void ParseValue(string s, ref int i, string prefix, Dictionary<string, string> dest)
            {
                SkipWhitespace(s, ref i);
                if (i >= s.Length) return;

                char c = s[i];
                if (c == '{')
                {
                    ParseObject(s, ref i, prefix, dest);
                }
                else if (c == '[')
                {
                    ParseArray(s, ref i, prefix, dest);
                }
                else if (c == '"')
                {
                    string str = ParseString(s, ref i);
                    if (!string.IsNullOrEmpty(prefix)) dest[prefix] = str;
                }
                else
                {
                    string prim = ParsePrimitive(s, ref i);
                    if (!string.IsNullOrEmpty(prefix) && !string.Equals(prim, "null", StringComparison.Ordinal))
                    {
                        dest[prefix] = prim;
                    }
                }
            }

            private static void ParseObject(string s, ref int i, string prefix, Dictionary<string, string> dest)
            {
                i++; // skip '{'
                SkipWhitespace(s, ref i);
                while (i < s.Length && s[i] != '}')
                {
                    if (s[i] == ',') { i++; SkipWhitespace(s, ref i); continue; }
                    if (s[i] != '"') { i++; continue; }

                    string key = ParseString(s, ref i);
                    SkipWhitespace(s, ref i);
                    if (i < s.Length && s[i] == ':') i++;

                    string nextPrefix = string.IsNullOrEmpty(prefix) ? key : $"{prefix}.{key}";
                    int before = dest.Count;
                    ParseValue(s, ref i, nextPrefix, dest);

                    // Also store leaf key name if not already present so flat Inspector keys match nested payloads too
                    if (dest.Count > before && !string.IsNullOrEmpty(prefix) && dest.TryGetValue(nextPrefix, out string leafVal) && !dest.ContainsKey(key))
                    {
                        dest[key] = leafVal;
                    }

                    SkipWhitespace(s, ref i);
                    if (i < s.Length && s[i] == ',') i++;
                    SkipWhitespace(s, ref i);
                }
                if (i < s.Length && s[i] == '}') i++;
            }

            private static void ParseArray(string s, ref int i, string prefix, Dictionary<string, string> dest)
            {
                i++; // skip '['
                SkipWhitespace(s, ref i);
                int elemIdx = 0;
                while (i < s.Length && s[i] != ']')
                {
                    if (s[i] == ',') { i++; SkipWhitespace(s, ref i); continue; }

                    // Unwrap first element of frames[] / array cleanly into both indexed and bare keys
                    if (elemIdx == 0)
                    {
                        string unwrapPrefix = string.Equals(prefix, "frames", StringComparison.OrdinalIgnoreCase) ? "" : prefix;
                        ParseValue(s, ref i, unwrapPrefix, dest);
                    }
                    else
                    {
                        var discarded = new Dictionary<string, string>();
                        ParseValue(s, ref i, "ignored", discarded);
                    }

                    elemIdx++;
                    SkipWhitespace(s, ref i);
                    if (i < s.Length && s[i] == ',') i++;
                    SkipWhitespace(s, ref i);
                }
                if (i < s.Length && s[i] == ']') i++;
            }

            private static string ParseString(string s, ref int i)
            {
                i++; // skip opening '"'
                var sb = new StringBuilder();
                while (i < s.Length)
                {
                    char c = s[i++];
                    if (c == '"') break;
                    if (c == '\\' && i < s.Length)
                    {
                        char esc = s[i++];
                        switch (esc)
                        {
                            case '"': sb.Append('"'); break;
                            case '\\': sb.Append('\\'); break;
                            case '/': sb.Append('/'); break;
                            case 'n': sb.Append('\n'); break;
                            case 'r': sb.Append('\r'); break;
                            case 't': sb.Append('\t'); break;
                            default: sb.Append(esc); break;
                        }
                    }
                    else
                    {
                        sb.Append(c);
                    }
                }
                return sb.ToString();
            }

            private static string ParsePrimitive(string s, ref int i)
            {
                int start = i;
                while (i < s.Length && s[i] != ',' && s[i] != '}' && s[i] != ']' && !char.IsWhiteSpace(s[i]))
                {
                    i++;
                }
                return s.Substring(start, i - start);
            }

            private static void SkipWhitespace(string s, ref int i)
            {
                while (i < s.Length && char.IsWhiteSpace(s[i])) i++;
            }
        }

        [Serializable]
        private class MqttRichEnvelope
        {
            public ExoAlert[] alerts;
            public ExoJointHealthSet joint_health;
        }
    }
}
