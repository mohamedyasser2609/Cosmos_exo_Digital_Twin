using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Rendering;

namespace CosmosBionics.DigitalTwin
{
    /// <summary>
    /// Builds an offline, URP-compatible Physiotherapy Gait Lab &amp; Rehabilitation Clinic
    /// around the Cosmos Bionics walkway (procedural vinyl floor, instrumented gait mat,
    /// meter markers &amp; labels, parallel bars with colliders, mocap cameras, plinth,
    /// wall monitor, branding, ceiling, lighting, and interactive trip obstacles).
    /// </summary>
    public class ClinicalGaitLabEnvironment : MonoBehaviour
    {
        private const int EnvVersion = 2;
        private const string VersionMarkerName = "EnvVersion_2";

        public class WalkwayObstacle
        {
            public GameObject Root;
            public Vector3 Center;
            public Vector3 HalfExtents;
            public bool IsSevere;
            public bool WasTriggered;
        }

        [Header("Walkway Dimensions")]
        public float walkwayLength = 24f;
        public float walkwayStartZ = -3f;
        public float walkwayWidth = 1.65f;
        public float parallelBarHalfWidth = 0.48f;
        public float parallelBarHeight = 0.94f;

        [Header("Interactive Obstacles")]
        public float lowObstacleHeight = 0.06f;
        public float highObstacleHeight = 0.16f;

        private readonly List<WalkwayObstacle> _obstacles = new List<WalkwayObstacle>();
        private Transform _envRoot;
        private Transform _obstacleRoot;
        private Collider _walkwayCollider;

        private Material _floorMat;
        private Material _matWalkway;
        private Material _stripeMat;
        private Material _steelMat;
        private Material _wallMat;
        private Material _darkPropMat;
        private Material _upholsteryMat;
        private Material _redLedMat;
        private Material _screenCyanMat;
        private Material _obstacleLowMat;
        private Material _obstacleHighMat;
        private Material _ceilingLightMat;

        private Texture2D _vinylFloorTex;
        private Texture2D _walkwayGridTex;

        public IReadOnlyList<WalkwayObstacle> Obstacles => _obstacles;
        public Collider WalkwayCollider => _walkwayCollider;

        private void OnDestroy()
        {
            if (_vinylFloorTex != null) Destroy(_vinylFloorTex);
            if (_walkwayGridTex != null) Destroy(_walkwayGridTex);
        }

        public void EnsureBuilt(bool forceRebuild = false)
        {
            Transform existing = transform.Find("Cosmos_GaitLab_Environment");
            if (existing != null)
            {
                bool versionMatches = existing.Find(VersionMarkerName) != null;
                if (!forceRebuild && versionMatches)
                {
                    _envRoot = existing;
                    _obstacleRoot = existing.Find("Interactive_Obstacles");
                    if (_obstacleRoot == null)
                    {
                        var go = new GameObject("Interactive_Obstacles");
                        go.transform.SetParent(_envRoot, false);
                        _obstacleRoot = go.transform;
                    }
                    Transform matTf = existing.Find("Gait_Walkway_Mat");
                    if (matTf != null) _walkwayCollider = matTf.GetComponent<Collider>();
                    return;
                }

                if (Application.isPlaying) Destroy(existing.gameObject);
                else DestroyImmediate(existing.gameObject);
            }

            CreateMaterials();
            BuildEnvironmentHierarchy();
            ConfigureSceneLightingAndBackdrop();
        }

        private Material CreateUrpMaterial(string matName, Color baseColor, float smoothness, float metallic = 0f, Color? emission = null)
        {
            Shader shader = Shader.Find("Universal Render Pipeline/Lit");
            if (shader == null && UnityEngine.Rendering.GraphicsSettings.currentRenderPipeline != null)
            {
                shader = UnityEngine.Rendering.GraphicsSettings.currentRenderPipeline.defaultShader;
            }
            if (shader == null) shader = Shader.Find("Standard");
            var mat = new Material(shader) { name = matName };

            if (mat.HasProperty("_BaseColor")) mat.SetColor("_BaseColor", baseColor);
            if (mat.HasProperty("_Color")) mat.SetColor("_Color", baseColor);
            if (mat.HasProperty("_Smoothness")) mat.SetFloat("_Smoothness", smoothness);
            if (mat.HasProperty("_Glossiness")) mat.SetFloat("_Glossiness", smoothness);
            if (mat.HasProperty("_Metallic")) mat.SetFloat("_Metallic", metallic);

            if (emission.HasValue && mat.HasProperty("_EmissionColor"))
            {
                mat.EnableKeyword("_EMISSION");
                mat.SetColor("_EmissionColor", emission.Value);
            }
            return mat;
        }

        private void CreateMaterials()
        {
            _floorMat = CreateUrpMaterial("Clinic_Floor_Mat", Color.white, 0.55f, 0.05f);
            _vinylFloorTex = BuildVinylFloorTexture();
            ApplyTiledTexture(_floorMat, _vinylFloorTex, new Vector2(7f, 17f));

            _matWalkway = CreateUrpMaterial("Clinic_Walkway_Mat", Color.white, 0.22f, 0.02f);
            _walkwayGridTex = BuildWalkwayGridTexture();
            ApplyTiledTexture(_matWalkway, _walkwayGridTex, new Vector2(1f, 12f));

            _stripeMat = CreateUrpMaterial("Clinic_Cyan_Line", new Color(0.024f, 0.714f, 0.831f), 0.55f, 0.1f, new Color(0.01f, 0.35f, 0.45f));
            _steelMat = CreateUrpMaterial("Clinic_Brushed_Steel", new Color(0.72f, 0.76f, 0.81f), 0.78f, 0.88f);
            _wallMat = CreateUrpMaterial("Clinic_Wall_Mat", new Color(0.16f, 0.20f, 0.27f), 0.15f, 0.0f);
            _darkPropMat = CreateUrpMaterial("Clinic_Dark_Prop", new Color(0.10f, 0.12f, 0.15f), 0.42f, 0.25f);
            _upholsteryMat = CreateUrpMaterial("Clinic_Plinth_Upholstery", new Color(0.35f, 0.55f, 0.70f), 0.32f, 0.0f);
            _redLedMat = CreateUrpMaterial("Clinic_Mocap_LED", new Color(0.95f, 0.12f, 0.12f), 0.8f, 0f, new Color(1.8f, 0.15f, 0.15f));
            _screenCyanMat = CreateUrpMaterial("Clinic_Monitor_Screen", new Color(0.04f, 0.30f, 0.40f), 0.85f, 0f, new Color(0.06f, 0.55f, 0.70f));
            _obstacleLowMat = CreateUrpMaterial("Obstacle_Low_Amber", new Color(0.96f, 0.62f, 0.04f), 0.45f, 0.15f, new Color(0.45f, 0.22f, 0.0f));
            _obstacleHighMat = CreateUrpMaterial("Obstacle_High_Red", new Color(0.94f, 0.27f, 0.27f), 0.45f, 0.15f, new Color(0.65f, 0.08f, 0.08f));
            _ceilingLightMat = CreateUrpMaterial("Clinic_Ceiling_Light", Color.white, 0.9f, 0f, new Color(1.4f, 1.55f, 1.75f));
        }

        private static void ApplyTiledTexture(Material mat, Texture2D tex, Vector2 scale)
        {
            if (mat == null || tex == null) return;
            if (mat.HasProperty("_BaseMap"))
            {
                mat.SetTexture("_BaseMap", tex);
                mat.SetTextureScale("_BaseMap", scale);
            }
            if (mat.HasProperty("_MainTex"))
            {
                mat.SetTexture("_MainTex", tex);
                mat.SetTextureScale("_MainTex", scale);
            }
        }

        private static Texture2D BuildVinylFloorTexture()
        {
            const int size = 512;
            var tex = new Texture2D(size, size, TextureFormat.RGBA32, true)
            {
                name = "Clinic_Vinyl_512",
                wrapMode = TextureWrapMode.Repeat,
                filterMode = FilterMode.Bilinear
            };

            var rng = new System.Random(7);
            Color baseCol = new Color(0.13f, 0.16f, 0.21f, 1f);
            Color[] pixels = new Color[size * size];

            for (int y = 0; y < size; y++)
            {
                bool lineY = (y % 64) == 0;
                for (int x = 0; x < size; x++)
                {
                    bool lineX = (x % 64) == 0;
                    float speckle = (float)(rng.NextDouble() - 0.5) * 0.016f;
                    float boost = (lineX || lineY) ? 0.03f : 0f;
                    pixels[y * size + x] = new Color(
                        Mathf.Clamp01(baseCol.r + boost + speckle),
                        Mathf.Clamp01(baseCol.g + boost + speckle),
                        Mathf.Clamp01(baseCol.b + boost + speckle),
                        1f);
                }
            }

            tex.SetPixels(pixels);
            tex.Apply(true, false);
            return tex;
        }

        private static Texture2D BuildWalkwayGridTexture()
        {
            const int size = 256;
            var tex = new Texture2D(size, size, TextureFormat.RGBA32, true)
            {
                name = "Clinic_Walkway_Grid_256",
                wrapMode = TextureWrapMode.Repeat,
                filterMode = FilterMode.Bilinear
            };

            Color baseCol = new Color(0.07f, 0.095f, 0.135f, 1f);
            Color gridCol = new Color(0.105f, 0.145f, 0.20f, 1f);
            Color[] pixels = new Color[size * size];

            for (int y = 0; y < size; y++)
            {
                bool lineY = (y % 32) == 0;
                for (int x = 0; x < size; x++)
                {
                    bool lineX = (x % 32) == 0;
                    pixels[y * size + x] = (lineX || lineY) ? gridCol : baseCol;
                }
            }

            tex.SetPixels(pixels);
            tex.Apply(true, false);
            return tex;
        }

        private void BuildEnvironmentHierarchy()
        {
            var rootGo = new GameObject("Cosmos_GaitLab_Environment");
            rootGo.transform.SetParent(transform, false);
            _envRoot = rootGo.transform;

            var marker = new GameObject(VersionMarkerName);
            marker.transform.SetParent(_envRoot, false);

            float centerZ = walkwayStartZ + walkwayLength * 0.5f;

            // Main clinical room floor
            CreatePrimitive("Clinic_Floor", PrimitiveType.Cube, _envRoot,
                new Vector3(0f, -0.06f, centerZ),
                new Vector3(14f, 0.1f, walkwayLength + 10f),
                _floorMat, withCollider: true);

            // Instrumented Gait Walkway Mat (top surface at y = 0.002)
            GameObject matGo = CreatePrimitive("Gait_Walkway_Mat", PrimitiveType.Cube, _envRoot,
                new Vector3(0f, -0.008f, centerZ),
                new Vector3(walkwayWidth, 0.02f, walkwayLength),
                _matWalkway, withCollider: true);
            _walkwayCollider = matGo.GetComponent<Collider>();

            // Glowing Cyan side guide strips
            CreatePrimitive("Walkway_Border_L", PrimitiveType.Cube, _envRoot,
                new Vector3(-walkwayWidth * 0.5f + 0.025f, 0.003f, centerZ),
                new Vector3(0.03f, 0.004f, walkwayLength),
                _stripeMat, withCollider: false);

            CreatePrimitive("Walkway_Border_R", PrimitiveType.Cube, _envRoot,
                new Vector3(walkwayWidth * 0.5f - 0.025f, 0.003f, centerZ),
                new Vector3(0.03f, 0.004f, walkwayLength),
                _stripeMat, withCollider: false);

            Font labelFont = Resources.GetBuiltinResource<Font>("LegacyRuntime.ttf");

            // Meter tick marks & flat distance labels ("2 m", "4 m", ...)
            int endM = Mathf.FloorToInt(walkwayStartZ + walkwayLength);
            for (int m = Mathf.CeilToInt(walkwayStartZ); m <= endM; m++)
            {
                bool isMajor = (m % 2 == 0);
                CreatePrimitive($"Meter_Tick_{m}m", PrimitiveType.Cube, _envRoot,
                    new Vector3(0f, 0.0035f, m),
                    new Vector3(isMajor ? 0.55f : 0.25f, 0.003f, 0.025f),
                    isMajor ? _stripeMat : _steelMat, withCollider: false);

                if (isMajor && m >= 0)
                {
                    CreateWorldLabel(
                        $"Dist_Label_{m}m",
                        _envRoot,
                        $"{m} m",
                        new Vector3(walkwayWidth * 0.5f + 0.12f, 0.006f, m),
                        Quaternion.Euler(90f, 0f, 0f),
                        48,
                        0.025f,
                        new Color(0.65f, 0.85f, 0.95f),
                        labelFont);
                }
            }

            // Rehabilitation Parallel Bars (with colliders for ragdoll interaction)
            BuildParallelBars(centerZ);

            // Clinic Architecture, Ceiling, Props & Branding
            BuildClinicRoom(centerZ, labelFont);

            var obsGo = new GameObject("Interactive_Obstacles");
            obsGo.transform.SetParent(_envRoot, false);
            _obstacleRoot = obsGo.transform;
        }

        private void BuildParallelBars(float centerZ)
        {
            Transform bars = new GameObject("Parallel_Bars").transform;
            bars.SetParent(_envRoot, false);

            float[] sides = { -parallelBarHalfWidth, parallelBarHalfWidth };
            foreach (float x in sides)
            {
                string side = x < 0 ? "L" : "R";
                GameObject rail = CreatePrimitive($"Handrail_{side}", PrimitiveType.Cylinder, bars,
                    new Vector3(x, parallelBarHeight, centerZ),
                    new Vector3(0.042f, walkwayLength * 0.5f, 0.042f),
                    _steelMat, withCollider: true);
                rail.transform.localRotation = Quaternion.Euler(90f, 0f, 0f);

                for (float z = walkwayStartZ + 1f; z <= walkwayStartZ + walkwayLength - 0.5f; z += 3f)
                {
                    CreatePrimitive($"Post_{side}_{z:0}", PrimitiveType.Cylinder, bars,
                        new Vector3(x, parallelBarHeight * 0.5f, z),
                        new Vector3(0.045f, parallelBarHeight * 0.5f, 0.045f),
                        _steelMat, withCollider: true);

                    CreatePrimitive($"BasePlate_{side}_{z:0}", PrimitiveType.Cylinder, bars,
                        new Vector3(x, 0.01f, z),
                        new Vector3(0.14f, 0.01f, 0.14f),
                        _darkPropMat, withCollider: false);
                }
            }
        }

        private void BuildClinicRoom(float centerZ, Font labelFont)
        {
            Transform room = new GameObject("Clinic_Architecture").transform;
            room.SetParent(_envRoot, false);

            float wallHeight = 3.8f;
            float wallX = 5.2f;

            CreatePrimitive("Clinic_Wall_L", PrimitiveType.Cube, room,
                new Vector3(-wallX, wallHeight * 0.5f, centerZ),
                new Vector3(0.2f, wallHeight, walkwayLength + 10f),
                _wallMat, withCollider: true);

            CreatePrimitive("Clinic_Wall_R", PrimitiveType.Cube, room,
                new Vector3(wallX, wallHeight * 0.5f, centerZ),
                new Vector3(0.2f, wallHeight, walkwayLength + 10f),
                _wallMat, withCollider: true);

            CreatePrimitive("Clinic_Back_Wall", PrimitiveType.Cube, room,
                new Vector3(0f, wallHeight * 0.5f, walkwayStartZ - 4.5f),
                new Vector3(wallX * 2f, wallHeight, 0.25f),
                _wallMat, withCollider: true);

            // Ceiling (shadowCastingMode = Off so directional light illuminates the lab cleanly)
            GameObject ceiling = CreatePrimitive("Clinic_Ceiling", PrimitiveType.Cube, room,
                new Vector3(0f, 3.85f, centerZ),
                new Vector3(10.6f, 0.1f, walkwayLength + 10f),
                _wallMat, withCollider: false);
            Renderer ceilRend = ceiling.GetComponent<Renderer>();
            if (ceilRend != null) ceilRend.shadowCastingMode = ShadowCastingMode.Off;

            // Architectural wall ribs + overhead light panels
            for (float z = walkwayStartZ; z <= walkwayStartZ + walkwayLength; z += 4f)
            {
                CreatePrimitive($"Wall_Pillar_L_{z:0}", PrimitiveType.Cube, room,
                    new Vector3(-wallX + 0.18f, wallHeight * 0.5f, z),
                    new Vector3(0.18f, wallHeight, 0.28f),
                    _steelMat, withCollider: false);

                CreatePrimitive($"Wall_Pillar_R_{z:0}", PrimitiveType.Cube, room,
                    new Vector3(wallX - 0.18f, wallHeight * 0.5f, z),
                    new Vector3(0.18f, wallHeight, 0.28f),
                    _steelMat, withCollider: false);

                CreatePrimitive($"Ceiling_Light_{z:0}", PrimitiveType.Cube, room,
                    new Vector3(0f, 3.45f, z),
                    new Vector3(1.4f, 0.05f, 0.35f),
                    _ceilingLightMat, withCollider: false);
            }

            // 6 Optical Motion-Capture Cameras mounted along clinic sides (no colliders)
            BuildMocapCameras(room);

            // Physiotherapy Treatment Plinth (no colliders)
            BuildTreatmentPlinth(room);

            // Wall Clinical Monitor on Clinic_Wall_R inner side (no colliders)
            BuildWallMonitor(room, wallX);

            // Wall Lab Title on Clinic_Wall_L inner face
            CreateWorldLabel(
                "Brand_Title",
                room,
                "EXOSKELETON DIGITAL TWIN",
                new Vector3(-5.08f, 2.7f, 6f),
                Quaternion.Euler(0f, -90f, 0f),
                84,
                0.045f,
                new Color(0.024f, 0.714f, 0.831f),
                labelFont);

            CreateWorldLabel(
                "Brand_Subtitle",
                room,
                "GAIT ANALYSIS & EXOSKELETON REHAB LAB",
                new Vector3(-5.08f, 2.25f, 6f),
                Quaternion.Euler(0f, -90f, 0f),
                64,
                0.025f,
                new Color(0.76f, 0.82f, 0.88f),
                labelFont);

            // Soft clinical fill light (studio rig provides primary key/rim)
            var fillGo = new GameObject("Clinic_Fill_Light");
            fillGo.transform.SetParent(room, false);
            fillGo.transform.position = new Vector3(-2.5f, 2.8f, 4f);
            var fillLight = fillGo.AddComponent<Light>();
            fillLight.type = LightType.Point;
            fillLight.range = 35f;
            fillLight.intensity = 0.8f;
            fillLight.color = new Color(0.75f, 0.88f, 1.0f);
        }

        private void BuildMocapCameras(Transform parent)
        {
            float[] xs = { -4.6f, 4.6f };
            float[] zs = { 0f, 9f, 18f };

            for (int xi = 0; xi < xs.Length; xi++)
            {
                for (int zi = 0; zi < zs.Length; zi++)
                {
                    float x = xs[xi];
                    float z = zs[zi];
                    var camRoot = new GameObject($"Mocap_Cam_{(x < 0 ? "L" : "R")}_{z:0}");
                    camRoot.transform.SetParent(parent, false);
                    camRoot.transform.localPosition = new Vector3(x, 2.9f, z);

                    // Vertical mounting pole up to ceiling
                    CreatePrimitive("Pole", PrimitiveType.Cylinder, camRoot.transform,
                        new Vector3(0f, 0.45f, 0f),
                        new Vector3(0.03f, 0.7f, 0.03f),
                        _steelMat, withCollider: false);

                    // Camera head aimed at walkway
                    var head = new GameObject("Head");
                    head.transform.SetParent(camRoot.transform, false);
                    head.transform.localPosition = Vector3.zero;
                    head.transform.LookAt(new Vector3(0f, 0.9f, z + 2f));

                    CreatePrimitive("Body", PrimitiveType.Cube, head.transform,
                        Vector3.zero,
                        new Vector3(0.12f, 0.09f, 0.16f),
                        _darkPropMat, withCollider: false);

                    CreatePrimitive("LED", PrimitiveType.Sphere, head.transform,
                        new Vector3(0f, 0f, 0.085f),
                        new Vector3(0.02f, 0.02f, 0.02f),
                        _redLedMat, withCollider: false);
                }
            }
        }

        private void BuildTreatmentPlinth(Transform parent)
        {
            var plinth = new GameObject("Treatment_Plinth");
            plinth.transform.SetParent(parent, false);
            plinth.transform.localPosition = new Vector3(3.2f, 0f, 4f);

            CreatePrimitive("Plinth_Top", PrimitiveType.Cube, plinth.transform,
                new Vector3(0f, 0.62f, 0f),
                new Vector3(0.7f, 0.08f, 1.9f),
                _upholsteryMat, withCollider: false);

            float[] lx = { -0.28f, 0.28f };
            float[] lz = { -0.82f, 0.82f };
            for (int i = 0; i < lx.Length; i++)
            {
                for (int j = 0; j < lz.Length; j++)
                {
                    CreatePrimitive($"Plinth_Leg_{i}_{j}", PrimitiveType.Cylinder, plinth.transform,
                        new Vector3(lx[i], 0.29f, lz[j]),
                        new Vector3(0.04f, 0.29f, 0.04f),
                        _steelMat, withCollider: false);
                }
            }
        }

        private void BuildWallMonitor(Transform parent, float wallX)
        {
            var mon = new GameObject("Clinic_Wall_Monitor");
            mon.transform.SetParent(parent, false);
            mon.transform.localPosition = new Vector3(wallX - 0.14f, 1.8f, 8f);

            CreatePrimitive("Monitor_Frame", PrimitiveType.Cube, mon.transform,
                Vector3.zero,
                new Vector3(0.05f, 0.7f, 1.2f),
                _darkPropMat, withCollider: false);

            GameObject screen = CreatePrimitive("Monitor_Screen", PrimitiveType.Quad, mon.transform,
                new Vector3(-0.028f, 0f, 0f),
                new Vector3(1.10f, 0.60f, 1f),
                _screenCyanMat, withCollider: false);
            screen.transform.localRotation = Quaternion.Euler(0f, 90f, 0f);
        }

        private static void CreateWorldLabel(
            string name,
            Transform parent,
            string text,
            Vector3 localPos,
            Quaternion localRot,
            int fontSize,
            float charSize,
            Color color,
            Font font)
        {
            var go = new GameObject(name);
            go.transform.SetParent(parent, false);
            go.transform.localPosition = localPos;
            go.transform.localRotation = localRot;

            var tm = go.AddComponent<TextMesh>();
            tm.text = text;
            tm.fontSize = fontSize;
            tm.characterSize = charSize;
            tm.anchor = TextAnchor.MiddleCenter;
            tm.alignment = TextAlignment.Center;
            tm.color = color;

            if (font != null)
            {
                tm.font = font;
                var mr = go.GetComponent<MeshRenderer>();
                if (mr != null)
                {
                    mr.sharedMaterial = font.material;
                }
            }
        }

        private void ConfigureSceneLightingAndBackdrop()
        {
            RenderSettings.fog = true;
            RenderSettings.fogMode = FogMode.Linear;
            RenderSettings.fogColor = new Color(0.08f, 0.11f, 0.17f);
            RenderSettings.fogStartDistance = 12f;
            RenderSettings.fogEndDistance = 32f;

            RenderSettings.ambientMode = AmbientMode.Trilight;
            RenderSettings.ambientSkyColor = new Color(0.32f, 0.40f, 0.52f);
            RenderSettings.ambientEquatorColor = new Color(0.20f, 0.25f, 0.33f);
            RenderSettings.ambientGroundColor = new Color(0.08f, 0.10f, 0.14f);

            Camera cam = Camera.main;
            if (cam != null)
            {
                cam.clearFlags = CameraClearFlags.SolidColor;
                cam.backgroundColor = new Color(0.08f, 0.11f, 0.17f);
            }
        }

        private static GameObject CreatePrimitive(
            string name,
            PrimitiveType type,
            Transform parent,
            Vector3 localPos,
            Vector3 localScale,
            Material mat,
            bool withCollider)
        {
            GameObject go = GameObject.CreatePrimitive(type);
            go.name = name;
            go.transform.SetParent(parent, false);
            go.transform.localPosition = localPos;
            go.transform.localScale = localScale;

            var rend = go.GetComponent<Renderer>();
            if (rend != null && mat != null)
            {
                rend.sharedMaterial = mat;
            }

            if (!withCollider)
            {
                var col = go.GetComponent<Collider>();
                if (col != null)
                {
                    if (Application.isPlaying) Destroy(col);
                    else DestroyImmediate(col);
                }
            }
            return go;
        }

        public WalkwayObstacle SpawnObstacle(Vector3 worldFloorPos, bool severe)
        {
            EnsureBuilt();
            if (_floorMat == null) CreateMaterials();

            float height = severe ? highObstacleHeight : lowObstacleHeight;
            float width = 0.62f;
            float depth = severe ? 0.16f : 0.12f;

            float clampedX = Mathf.Clamp(worldFloorPos.x, -parallelBarHalfWidth + 0.12f, parallelBarHalfWidth - 0.12f);
            float clampedZ = Mathf.Clamp(worldFloorPos.z, walkwayStartZ + 0.5f, walkwayStartZ + walkwayLength - 0.5f);

            Vector3 center = new Vector3(clampedX, height * 0.5f, clampedZ);
            GameObject obsGo = CreatePrimitive(
                severe ? $"Obstacle_High_{_obstacles.Count + 1}" : $"Obstacle_Low_{_obstacles.Count + 1}",
                PrimitiveType.Cube,
                _obstacleRoot,
                center,
                new Vector3(width, height, depth),
                severe ? _obstacleHighMat : _obstacleLowMat,
                withCollider: true);

            var data = new WalkwayObstacle
            {
                Root = obsGo,
                Center = center,
                HalfExtents = new Vector3(width * 0.5f, height * 0.5f, depth * 0.5f),
                IsSevere = severe,
                WasTriggered = false
            };
            _obstacles.Add(data);
            return data;
        }

        public void ClearObstacles()
        {
            for (int i = 0; i < _obstacles.Count; i++)
            {
                if (_obstacles[i].Root != null)
                {
                    if (Application.isPlaying) Destroy(_obstacles[i].Root);
                    else DestroyImmediate(_obstacles[i].Root);
                }
            }
            _obstacles.Clear();
        }

        public void ResetObstacleTriggers()
        {
            for (int i = 0; i < _obstacles.Count; i++)
            {
                _obstacles[i].WasTriggered = false;
            }
        }

        /// <summary>
        /// Check whether a swinging foot sole swept into any active walkway obstacle below clearance height.
        /// </summary>
        public bool CheckSwingFootCollision(
            Vector3 prevFootWorld,
            Vector3 currFootWorld,
            out WalkwayObstacle hitObstacle)
        {
            hitObstacle = null;
            float forwardDelta = currFootWorld.z - prevFootWorld.z;
            if (forwardDelta <= 0.0005f)
            {
                return false;
            }

            float minZ = Mathf.Min(prevFootWorld.z, currFootWorld.z) - 0.06f;
            float maxZ = Mathf.Max(prevFootWorld.z, currFootWorld.z) + 0.08f;

            for (int i = 0; i < _obstacles.Count; i++)
            {
                WalkwayObstacle obs = _obstacles[i];
                if (obs.WasTriggered || obs.Root == null) continue;

                float obsTopY = obs.Center.y + obs.HalfExtents.y;
                float obsMinZ = obs.Center.z - obs.HalfExtents.z;
                float obsMaxZ = obs.Center.z + obs.HalfExtents.z;
                float obsMinX = obs.Center.x - obs.HalfExtents.x - 0.08f;
                float obsMaxX = obs.Center.x + obs.HalfExtents.x + 0.08f;

                bool overlapsZ = maxZ >= obsMinZ && minZ <= obsMaxZ;
                bool overlapsX = currFootWorld.x >= obsMinX && currFootWorld.x <= obsMaxX;
                bool belowTop = currFootWorld.y <= obsTopY + 0.08f;

                if (overlapsZ && overlapsX && belowTop)
                {
                    obs.WasTriggered = true;
                    hitObstacle = obs;
                    return true;
                }
            }
            return false;
        }
    }
}
