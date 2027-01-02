using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

namespace CosmosBionics.DigitalTwin.Editor
{
    public static class CosmosSceneSetup
    {
        [MenuItem("Cosmos Bionics/Setup Digital Twin on Eksoskeleton0.1")]
        public static void AttachDigitalTwinComponents()
        {
            GameObject root = GameObject.Find("Eksoskeleton0.1");
            if (root == null)
            {
                root = GameObject.Find("Exo_Root");
            }

            if (root == null)
            {
                EditorUtility.DisplayDialog(
                    "Cosmos Bionics Setup",
                    "Could not find 'Eksoskeleton0.1' in the active scene. Please open SampleScene or place the FBX in the scene first.",
                    "OK");
                return;
            }

            // Build or refresh the realistic Physiotherapy Gait Lab environment
            var envHost = GameObject.Find("Cosmos_GaitLab_Host");
            if (envHost == null)
            {
                envHost = new GameObject("Cosmos_GaitLab_Host");
                Undo.RegisterCreatedObjectUndo(envHost, "Create Cosmos Gait Lab");
            }

            var gaitLab = envHost.GetComponent<ClinicalGaitLabEnvironment>();
            if (gaitLab == null)
            {
                gaitLab = Undo.AddComponent<ClinicalGaitLabEnvironment>(envHost);
            }
            gaitLab.EnsureBuilt(forceRebuild: true);

            // Attach modular visual, gait, ragdoll, and telemetry components
            if (root.GetComponent<ExoVisualStyler>() == null)
            {
                Undo.AddComponent<ExoVisualStyler>(root);
            }
            if (root.GetComponent<HumanGaitSecondaryMotion>() == null)
            {
                Undo.AddComponent<HumanGaitSecondaryMotion>(root);
            }
            if (root.GetComponent<ExoRagdollController>() == null)
            {
                Undo.AddComponent<ExoRagdollController>(root);
            }

            var player = root.GetComponent<ExoTelemetryPlayer>();
            if (player == null)
            {
                player = Undo.AddComponent<ExoTelemetryPlayer>(root);
            }
            player.gaitLab = gaitLab;

            if (player.targetCamera == null && Camera.main != null)
            {
                player.targetCamera = Camera.main;
            }

            // Attach MqttTelemetryClient automatically if present in the project
            var mqttType = System.Type.GetType("CosmosBionics.DigitalTwin.MqttTelemetryClient, Assembly-CSharp");
            if (mqttType != null && root.GetComponent(mqttType) == null)
            {
                Undo.AddComponent(root, mqttType);
            }

            EditorUtility.SetDirty(envHost);
            EditorUtility.SetDirty(root);
            EditorSceneManager.MarkSceneDirty(root.scene);
            Selection.activeGameObject = root;

            Debug.Log("[Exoskeleton] Built Clinical Gait Lab v2 and attached Visual Styler, Secondary Gait Motion, Ragdoll Controller, and Telemetry scripts to " + root.name + ". Press Ctrl+S to save, then press Play!");
        }

        [MenuItem("Exoskeleton/Build WebGL (Builds/WebGL)")]
        public static void BuildWebGL()
        {
            string activeScene = EditorSceneManager.GetActiveScene().path;
            if (string.IsNullOrEmpty(activeScene))
            {
                activeScene = "Assets/CosmosBiomechanics/Validation.unity";
            }

            string outDir = System.IO.Path.GetFullPath("Builds/WebGL");
            System.IO.Directory.CreateDirectory(outDir);

            var options = new BuildPlayerOptions
            {
                scenes = new[] { activeScene },
                locationPathName = outDir,
                target = BuildTarget.WebGL,
                options = BuildOptions.None
            };

            var report = BuildPipeline.BuildPlayer(options);
            Debug.Log($"[Exoskeleton] WebGL build of '{activeScene}' finished with result: {report.summary.result} -> {outDir}");
        }
    }
}
