using System.Collections;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;

namespace CosmosBionics.DigitalTwin
{
    /// <summary>
    /// Upgrades the exoskeleton FBX materials to product-grade URP PBR materials and
    /// configures studio-clinic post-processing, three-point lighting, and reflection probe.
    /// </summary>
    public class ExoVisualStyler : MonoBehaviour
    {
        public enum HumanStyle
        {
            RealisticSkin,
            StudioMannequin
        }

        [Header("Human Appearance")]
        public HumanStyle humanStyle = HumanStyle.RealisticSkin;

        private readonly Dictionary<string, Material> _materialCache = new Dictionary<string, Material>();
        private Texture2D _carbonTwillTex;
        private Transform _followTarget;
        private Transform _studioLightRig;
        private GameObject _volumeGo;
        private GameObject _probeGo;
        private VolumeProfile _runtimeProfile;

        private static readonly int BaseColorId = Shader.PropertyToID("_BaseColor");
        private static readonly int ColorId = Shader.PropertyToID("_Color");
        private static readonly int BaseMapId = Shader.PropertyToID("_BaseMap");
        private static readonly int MainTexId = Shader.PropertyToID("_MainTex");
        private static readonly int MetallicId = Shader.PropertyToID("_Metallic");
        private static readonly int SmoothnessId = Shader.PropertyToID("_Smoothness");
        private static readonly int GlossinessId = Shader.PropertyToID("_Glossiness");
        private static readonly int EmissionColorId = Shader.PropertyToID("_EmissionColor");

        private void OnDestroy()
        {
            foreach (var kv in _materialCache)
            {
                if (kv.Value != null) Destroy(kv.Value);
            }
            _materialCache.Clear();

            if (_carbonTwillTex != null)
            {
                Destroy(_carbonTwillTex);
                _carbonTwillTex = null;
            }
            if (_runtimeProfile != null)
            {
                Destroy(_runtimeProfile);
                _runtimeProfile = null;
            }
            if (_studioLightRig != null)
            {
                Destroy(_studioLightRig.gameObject);
                _studioLightRig = null;
            }
            if (_volumeGo != null)
            {
                Destroy(_volumeGo);
                _volumeGo = null;
            }
            if (_probeGo != null)
            {
                Destroy(_probeGo);
                _probeGo = null;
            }
        }

        private void LateUpdate()
        {
            if (_studioLightRig != null && _followTarget != null)
            {
                Vector3 p = _followTarget.position;
                _studioLightRig.position = new Vector3(p.x, 0f, p.z);
            }
        }

        public void ApplyMaterials(Transform root)
        {
            if (root == null) return;

            Renderer[] renderers = root.GetComponentsInChildren<Renderer>(true);
            for (int rIdx = 0; rIdx < renderers.Length; rIdx++)
            {
                Renderer r = renderers[rIdx];
                if (r == null) continue;

                // Hide brand logo meshes on the model without altering the FBX hierarchy
                if (r.gameObject.name.IndexOf("Logo", System.StringComparison.OrdinalIgnoreCase) >= 0)
                {
                    r.enabled = false;
                    continue;
                }

                r.shadowCastingMode = ShadowCastingMode.On;
                r.receiveShadows = true;

                Material[] shared = r.sharedMaterials;
                if (shared == null || shared.Length == 0) continue;

                bool changed = false;
                Material[] updated = new Material[shared.Length];
                for (int i = 0; i < shared.Length; i++)
                {
                    Material src = shared[i];
                    if (src == null)
                    {
                        updated[i] = null;
                        continue;
                    }

                    string cleanName = src.name.Replace(" (Instance)", "").Trim();
                    Material mapped = GetOrCreateMappedMaterial(cleanName);
                    if (mapped != null)
                    {
                        updated[i] = mapped;
                        changed = true;
                    }
                    else
                    {
                        updated[i] = src;
                    }
                }

                if (changed)
                {
                    r.sharedMaterials = updated;
                }
            }
        }

        private Material GetOrCreateMappedMaterial(string matName)
        {
            string cacheKey = matName.StartsWith("Mat_Motor_") ? matName : (matName == "Man_Skin" ? $"Man_Skin_{humanStyle}" : matName);
            if (_materialCache.TryGetValue(cacheKey, out Material cached) && cached != null)
            {
                return cached;
            }

            Material created = null;
            if (matName.StartsWith("Mat_Motor_"))
            {
                created = CreatePbrMaterial(
                    matName,
                    new Color(0.93f, 0.94f, 0.96f),
                    0f,
                    0.82f,
                    enableEmission: true,
                    emissionColor: new Color(0.02f, 0.47f, 0.66f));
            }
            else
            {
                switch (matName)
                {
                    case "Exo_Black":
                        created = CreatePbrMaterial(
                            "PBR_Exo_Black",
                            new Color(0.035f, 0.037f, 0.042f),
                            0.35f,
                            0.62f,
                            enableEmission: false,
                            emissionColor: Color.black);
                        ApplyCarbonTwillTexture(created);
                        break;
                    case "Exo_White":
                        created = CreatePbrMaterial("PBR_Exo_White", new Color(0.93f, 0.94f, 0.96f), 0f, 0.82f, false, Color.black);
                        break;
                    case "Exo_Silver":
                        created = CreatePbrMaterial("PBR_Exo_Silver", new Color(0.80f, 0.82f, 0.85f), 1.0f, 0.72f, false, Color.black);
                        break;
                    case "Exo_DarkGrey":
                        created = CreatePbrMaterial("PBR_Exo_DarkGrey", new Color(0.12f, 0.13f, 0.15f), 0.2f, 0.45f, false, Color.black);
                        break;
                    case "Exo_Label":
                        created = CreatePbrMaterial("PBR_Exo_Label", new Color(0.12f, 0.13f, 0.15f), 0.2f, 0.45f, false, Color.black);
                        break;
                    case "Exo_Warn":
                        Color warnCol = new Color(0.95f, 0.55f, 0.08f);
                        created = CreatePbrMaterial("PBR_Exo_Warn", warnCol, 0f, 0.40f, true, warnCol * 0.3f);
                        break;
                    case "Man_Skin":
                        Color skinCol = humanStyle == HumanStyle.RealisticSkin
                            ? new Color(0.80f, 0.60f, 0.48f)
                            : new Color(0.62f, 0.64f, 0.67f);
                        created = CreatePbrMaterial(cacheKey, skinCol, 0f, 0.38f, false, Color.black);
                        break;
                    case "Man_Shirt":
                        created = CreatePbrMaterial("PBR_Man_Shirt", new Color(0.10f, 0.16f, 0.28f), 0f, 0.20f, false, Color.black);
                        break;
                    case "Man_Jeans":
                        created = CreatePbrMaterial("PBR_Man_Jeans", new Color(0.12f, 0.16f, 0.24f), 0f, 0.15f, false, Color.black);
                        break;
                    case "Man_Shoe":
                        created = CreatePbrMaterial("PBR_Man_Shoe", new Color(0.90f, 0.90f, 0.92f), 0f, 0.35f, false, Color.black);
                        break;
                }
            }

            if (created != null)
            {
                _materialCache[cacheKey] = created;
            }
            return created;
        }

        private Material CreatePbrMaterial(
            string matName,
            Color baseColor,
            float metallic,
            float smoothness,
            bool enableEmission,
            Color emissionColor)
        {
            Shader shader = Shader.Find("Universal Render Pipeline/Lit");
            if (shader == null && GraphicsSettings.currentRenderPipeline != null)
            {
                shader = GraphicsSettings.currentRenderPipeline.defaultShader;
            }
            if (shader == null) shader = Shader.Find("Standard");

            var mat = new Material(shader) { name = matName };
            if (mat.HasProperty(BaseColorId)) mat.SetColor(BaseColorId, baseColor);
            if (mat.HasProperty(ColorId)) mat.SetColor(ColorId, baseColor);
            if (mat.HasProperty(MetallicId)) mat.SetFloat(MetallicId, metallic);
            if (mat.HasProperty(SmoothnessId)) mat.SetFloat(SmoothnessId, smoothness);
            if (mat.HasProperty(GlossinessId)) mat.SetFloat(GlossinessId, smoothness);

            if (enableEmission)
            {
                mat.EnableKeyword("_EMISSION");
                if (mat.HasProperty(EmissionColorId)) mat.SetColor(EmissionColorId, emissionColor);
            }
            else
            {
                mat.DisableKeyword("_EMISSION");
                if (mat.HasProperty(EmissionColorId)) mat.SetColor(EmissionColorId, Color.black);
            }

            return mat;
        }

        private void ApplyCarbonTwillTexture(Material mat)
        {
            if (_carbonTwillTex == null)
            {
                const int size = 128;
                _carbonTwillTex = new Texture2D(size, size, TextureFormat.RGBA32, true)
                {
                    name = "Carbon_Twill_128",
                    wrapMode = TextureWrapMode.Repeat,
                    filterMode = FilterMode.Bilinear
                };

                Color darkTone = new Color(0.03f, 0.03f, 0.035f, 1f);
                Color lightTone = new Color(0.055f, 0.058f, 0.065f, 1f);
                Color[] pixels = new Color[size * size];

                for (int y = 0; y < size; y++)
                {
                    for (int x = 0; x < size; x++)
                    {
                        bool stripe = (((x + y) / 8) % 2) == 0;
                        bool weave = ((x % 8) < 4) ^ ((y % 8) < 4);
                        pixels[y * size + x] = (stripe ^ weave) ? lightTone : darkTone;
                    }
                }

                _carbonTwillTex.SetPixels(pixels);
                _carbonTwillTex.Apply(true, false);
            }

            if (mat.HasProperty(BaseMapId))
            {
                mat.SetTexture(BaseMapId, _carbonTwillTex);
                mat.SetTextureScale(BaseMapId, new Vector2(6f, 6f));
            }
            if (mat.HasProperty(MainTexId))
            {
                mat.SetTexture(MainTexId, _carbonTwillTex);
                mat.SetTextureScale(MainTexId, new Vector2(6f, 6f));
            }
        }

        public void ApplySceneLook(Camera cam, Transform followTarget)
        {
            _followTarget = followTarget;

            SetupPostProcessingVolume();
            ConfigureCamera(cam);
            ConfigureDirectionalLight();
            SetupStudioLightRig(followTarget);
#if !UNITY_WEBGL || UNITY_EDITOR
            SetupReflectionProbe();
#endif
        }

        private void SetupPostProcessingVolume()
        {
            if (_volumeGo != null) return;

            _volumeGo = new GameObject("Cosmos_PostProcess_Volume");
            var volume = _volumeGo.AddComponent<Volume>();
            volume.isGlobal = true;
            volume.priority = 10f;

            _runtimeProfile = ScriptableObject.CreateInstance<VolumeProfile>();

            var tonemapping = _runtimeProfile.Add<Tonemapping>(true);
            tonemapping.mode.Override(TonemappingMode.ACES);

            var bloom = _runtimeProfile.Add<Bloom>(true);
            bloom.threshold.Override(1.0f);
            bloom.intensity.Override(0.55f);
            bloom.scatter.Override(0.65f);

            var colorAdj = _runtimeProfile.Add<ColorAdjustments>(true);
            colorAdj.postExposure.Override(0.1f);
            colorAdj.contrast.Override(12f);
            colorAdj.saturation.Override(6f);

            var vignette = _runtimeProfile.Add<Vignette>(true);
            vignette.intensity.Override(0.22f);
            vignette.smoothness.Override(0.4f);

            var wb = _runtimeProfile.Add<WhiteBalance>(true);
            wb.temperature.Override(-4f);

            volume.profile = _runtimeProfile;
        }

        private static void ConfigureCamera(Camera cam)
        {
            if (cam == null) return;

            var camData = cam.GetUniversalAdditionalCameraData();
            if (camData != null)
            {
                camData.renderPostProcessing = true;
                camData.antialiasing = AntialiasingMode.SubpixelMorphologicalAntiAliasing;
                camData.antialiasingQuality = AntialiasingQuality.High;
            }

            cam.fieldOfView = 38f;
            cam.nearClipPlane = 0.05f;
        }

        private static void ConfigureDirectionalLight()
        {
            Light[] lights = FindObjectsByType<Light>();
            for (int i = 0; i < lights.Length; i++)
            {
                if (lights[i] != null && lights[i].type == LightType.Directional)
                {
                    Light dir = lights[i];
                    dir.intensity = 2.0f;
                    dir.useColorTemperature = true;
                    dir.colorTemperature = 5600f;
                    dir.shadows = LightShadows.Soft;
                    dir.shadowStrength = 0.8f;
                    dir.transform.rotation = Quaternion.Euler(48f, -38f, 0f);
                    break;
                }
            }
        }

        private void SetupStudioLightRig(Transform followTarget)
        {
            if (_studioLightRig != null) return;

            var rigGo = new GameObject("Studio_Light_Rig");
            _studioLightRig = rigGo.transform;
            if (followTarget != null)
            {
                _studioLightRig.position = new Vector3(followTarget.position.x, 0f, followTarget.position.z);
            }

            // Key Spotlight
            var keyGo = new GameObject("Studio_Key_Spot");
            keyGo.transform.SetParent(_studioLightRig, false);
            keyGo.transform.localPosition = new Vector3(-1.6f, 2.6f, 1.8f);
            keyGo.transform.localRotation = Quaternion.LookRotation(new Vector3(0f, 1f, 0f) - keyGo.transform.localPosition);
            var key = keyGo.AddComponent<Light>();
            key.type = LightType.Spot;
            key.intensity = 18f;
            key.range = 8f;
            key.spotAngle = 55f;
            key.shadows = LightShadows.Soft;
            key.useColorTemperature = true;
            key.colorTemperature = 5000f;

            // Rim Spotlight
            var rimGo = new GameObject("Studio_Rim_Spot");
            rimGo.transform.SetParent(_studioLightRig, false);
            rimGo.transform.localPosition = new Vector3(1.4f, 2.2f, -2.2f);
            rimGo.transform.localRotation = Quaternion.LookRotation(new Vector3(0f, 1.1f, 0f) - rimGo.transform.localPosition);
            var rim = rimGo.AddComponent<Light>();
            rim.type = LightType.Spot;
            rim.color = new Color(0.55f, 0.85f, 1f);
            rim.intensity = 14f;
            rim.range = 9f;
            rim.spotAngle = 60f;
            rim.shadows = LightShadows.None;
        }

        private void SetupReflectionProbe()
        {
            if (_probeGo != null) return;

            _probeGo = new GameObject("Clinic_Reflection_Probe");
            _probeGo.transform.position = new Vector3(0f, 1.5f, 9f);
            var probe = _probeGo.AddComponent<ReflectionProbe>();
            probe.size = new Vector3(11f, 4f, 30f);
            probe.mode = ReflectionProbeMode.Realtime;
            probe.refreshMode = ReflectionProbeRefreshMode.ViaScripting;
            probe.timeSlicingMode = ReflectionProbeTimeSlicingMode.NoTimeSlicing;
            probe.resolution = 256;
            probe.boxProjection = true;

            if (isActiveAndEnabled)
            {
                StartCoroutine(RenderProbeWithoutExoskeleton(probe));
            }
        }

        private IEnumerator RenderProbeWithoutExoskeleton(ReflectionProbe probe)
        {
            yield return null;
            if (probe == null) yield break;

            Renderer[] exoRenderers = GetComponentsInChildren<Renderer>(true);
            bool[] prevEnabled = new bool[exoRenderers.Length];
            try
            {
                for (int i = 0; i < exoRenderers.Length; i++)
                {
                    if (exoRenderers[i] != null)
                    {
                        prevEnabled[i] = exoRenderers[i].enabled;
                        exoRenderers[i].enabled = false;
                    }
                }

                int renderId = probe.RenderProbe();
                int guardFrames = 0;
                while (probe != null && renderId >= 0 && !probe.IsFinishedRendering(renderId) && guardFrames < 3)
                {
                    guardFrames++;
                    yield return null;
                }
            }
            finally
            {
                for (int i = 0; i < exoRenderers.Length; i++)
                {
                    if (exoRenderers[i] != null)
                    {
                        exoRenderers[i].enabled = prevEnabled[i];
                    }
                }
            }
        }
    }
}
