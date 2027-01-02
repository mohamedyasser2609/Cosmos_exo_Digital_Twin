using System;
using System.Collections.Generic;
using UnityEngine;

namespace CosmosBionics.DigitalTwin
{
    /// <summary>
    /// Adds human-like biomechanical secondary gait motion on top of 50 Hz hip/knee telemetry:
    /// - Pelvis yaw, lateral weight shift, and coronal obliquity (roll)
    /// - Upper-body trunk lean, subtle respiratory sway, and axial counter-rotation
    /// - Reciprocal shoulder-pivoted arm + crutch swing
    /// - Foot-flat ankle grounding during stance and toe-off/dorsiflexion during swing
    /// </summary>
    public class HumanGaitSecondaryMotion : MonoBehaviour
    {
        [Header("Secondary Gait Motion")]
        public bool enableSecondaryMotion = true;
        public float trunkLeanDeg = 5.0f;
        public float ankleAxisSign = 1.0f;

        public Transform UpperBody { get; private set; }
        public Transform ArmPivotL { get; private set; }
        public Transform ArmPivotR { get; private set; }
        public Transform AnkleL { get; private set; }
        public Transform AnkleR { get; private set; }

        private Quaternion _restUpperBodyLocal = Quaternion.identity;
        private Quaternion _restArmPivotLLocal = Quaternion.identity;
        private Quaternion _restArmPivotRLocal = Quaternion.identity;
        private Quaternion _restRootWorldRot = Quaternion.identity;
        private Quaternion _restAnkleRelRootL = Quaternion.identity;
        private Quaternion _restAnkleRelRootR = Quaternion.identity;

        private float _smoothYaw;
        private float _smoothRoll;
        private float _smoothLateralX;
        private float _yawVel;
        private float _rollVel;
        private float _latVel;

        private float _prevKneeL;
        private float _prevKneeR;
        private bool _hasPrevKnee;
        private bool _initialized;

        private static readonly string[] UpperBodyDirectNames =
        {
            "Man_Torso",
            "Man_Neck",
            "Man_Head",
            "Back_Plate",
            "Battery_Pack",
            "Logo_Arc",
            "Logo_Ring",
            "Shoulder_Strap_L",
            "Shoulder_Strap_R"
        };

        public void Initialize(ExoTelemetryPlayer player)
        {
            if (_initialized || player == null) return;
            _initialized = true;

            Transform root = transform;
            _restRootWorldRot = root.rotation;

            AnkleL = FindChildRecursive(root, "Ankle_L");
            AnkleR = FindChildRecursive(root, "Ankle_R");

            // Create UpperBody_Pivot at local midpoint of Hip_L and Hip_R
            Vector3 midLocal = new Vector3(0f, 0f, 0.92f);
            if (player.hipL != null && player.hipR != null)
            {
                midLocal = 0.5f * (player.hipL.localPosition + player.hipR.localPosition);
            }

            Transform existingUpper = root.Find("UpperBody_Pivot");
            if (existingUpper != null)
            {
                UpperBody = existingUpper;
            }
            else
            {
                var upperGo = new GameObject("UpperBody_Pivot");
                upperGo.transform.SetParent(root, false);
                upperGo.transform.localPosition = midLocal;
                upperGo.transform.localRotation = Quaternion.identity;
                upperGo.transform.localScale = Vector3.one;
                UpperBody = upperGo.transform;
            }

            // Collect root children to reparent into UpperBody_Pivot before mutating hierarchy
            var toMoveToUpper = new List<Transform>();
            for (int i = 0; i < root.childCount; i++)
            {
                Transform ch = root.GetChild(i);
                if (ch == UpperBody) continue;

                bool move = ch.name.StartsWith("Pack_", StringComparison.Ordinal);
                if (!move)
                {
                    for (int n = 0; n < UpperBodyDirectNames.Length; n++)
                    {
                        if (string.Equals(ch.name, UpperBodyDirectNames[n], StringComparison.Ordinal))
                        {
                            move = true;
                            break;
                        }
                    }
                }
                if (move) toMoveToUpper.Add(ch);
            }

            for (int i = 0; i < toMoveToUpper.Count; i++)
            {
                toMoveToUpper[i].SetParent(UpperBody, true);
            }

            // Create shoulder-pivoted ArmPivot_L and ArmPivot_R under UpperBody_Pivot
            ArmPivotL = CreateAndReparentArmPivot(root, "L");
            ArmPivotR = CreateAndReparentArmPivot(root, "R");

            _restUpperBodyLocal = UpperBody.localRotation;
            if (ArmPivotL != null) _restArmPivotLLocal = ArmPivotL.localRotation;
            if (ArmPivotR != null) _restArmPivotRLocal = ArmPivotR.localRotation;

            if (AnkleL != null) _restAnkleRelRootL = Quaternion.Inverse(_restRootWorldRot) * AnkleL.rotation;
            if (AnkleR != null) _restAnkleRelRootR = Quaternion.Inverse(_restRootWorldRot) * AnkleR.rotation;
        }

        private Transform CreateAndReparentArmPivot(Transform root, string side)
        {
            string pivotName = $"ArmPivot_{side}";
            Transform existing = UpperBody.Find(pivotName);
            Transform shoulder = FindChildRecursive(root, $"Arm_Shoulder_{side}");

            Transform pivot;
            if (existing != null)
            {
                pivot = existing;
            }
            else
            {
                var pivotGo = new GameObject(pivotName);
                pivotGo.transform.SetParent(UpperBody, false);
                if (shoulder != null)
                {
                    pivotGo.transform.position = shoulder.position;
                }
                pivotGo.transform.localRotation = Quaternion.identity;
                pivotGo.transform.localScale = Vector3.one;
                pivot = pivotGo.transform;
            }

            string[] armNames =
            {
                $"Arm_Shoulder_{side}",
                $"Arm_Sleeve_{side}",
                $"Arm_Upper_{side}",
                $"Crutch_Ctrl_{side}"
            };

            for (int i = 0; i < armNames.Length; i++)
            {
                Transform part = FindChildRecursive(root, armNames[i]);
                if (part != null && part.parent != pivot)
                {
                    part.SetParent(pivot, true);
                }
            }

            return pivot;
        }

        public void ResetSmoothing()
        {
            _smoothYaw = 0f;
            _smoothRoll = 0f;
            _smoothLateralX = 0f;
            _yawVel = 0f;
            _rollVel = 0f;
            _latVel = 0f;
            _hasPrevKnee = false;
        }

        public void ApplySecondary(
            float hipL,
            float hipR,
            float kneeL,
            float kneeR,
            float stanceWeightL,
            float dt,
            float hipAxisSign,
            out float pelvisYaw,
            out float pelvisRoll,
            out float lateralX)
        {
            if (!enableSecondaryMotion)
            {
                pelvisYaw = 0f;
                pelvisRoll = 0f;
                lateralX = 0f;
                if (UpperBody != null) UpperBody.localRotation = _restUpperBodyLocal;
                if (ArmPivotL != null) ArmPivotL.localRotation = _restArmPivotLLocal;
                if (ArmPivotR != null) ArmPivotR.localRotation = _restArmPivotRLocal;
                return;
            }

            float safeDt = Mathf.Max(dt, 0.001f);
            float phase = Mathf.Clamp((hipL - hipR) / 30f, -1f, 1f);
            float targetYaw = 4.0f * phase;

            float sd = 2f * stanceWeightL - 1f; // +1 = left stance
            float targetRoll = -2.5f * sd;
            float targetLateralX = -0.03f * sd; // left is -X

            _smoothYaw = Mathf.SmoothDamp(_smoothYaw, targetYaw, ref _yawVel, 0.08f, Mathf.Infinity, safeDt);
            _smoothRoll = Mathf.SmoothDamp(_smoothRoll, targetRoll, ref _rollVel, 0.08f, Mathf.Infinity, safeDt);
            _smoothLateralX = Mathf.SmoothDamp(_smoothLateralX, targetLateralX, ref _latVel, 0.08f, Mathf.Infinity, safeDt);

            pelvisYaw = _smoothYaw;
            pelvisRoll = _smoothRoll;
            lateralX = _smoothLateralX;

            if (UpperBody != null)
            {
                float breath = 0.6f * Mathf.Sin(2f * Mathf.PI * 0.25f * Time.time);
                UpperBody.localRotation = _restUpperBodyLocal
                    * Quaternion.AngleAxis(trunkLeanDeg + breath, Vector3.right)
                    * Quaternion.AngleAxis(-0.5f * pelvisYaw, Vector3.forward);
            }

            if (ArmPivotL != null)
            {
                float swingL = Mathf.Clamp(hipR * 0.3f, -2f, 9f);
                ArmPivotL.localRotation = _restArmPivotLLocal * Quaternion.AngleAxis(swingL * hipAxisSign, Vector3.right);
            }

            if (ArmPivotR != null)
            {
                float swingR = Mathf.Clamp(hipL * 0.3f, -2f, 9f);
                ArmPivotR.localRotation = _restArmPivotRLocal * Quaternion.AngleAxis(swingR * hipAxisSign, Vector3.right);
            }
        }

        public void ApplyAnkles(float kneeL, float kneeR, float stanceWeightL, float pelvisYaw)
        {
            if (!enableSecondaryMotion)
            {
                _prevKneeL = kneeL;
                _prevKneeR = kneeR;
                _hasPrevKnee = true;
                return;
            }

            bool kneeLIncreasing = _hasPrevKnee && (kneeL > _prevKneeL);
            bool kneeRIncreasing = _hasPrevKnee && (kneeR > _prevKneeR);

            ApplySingleAnkle(AnkleL, _restAnkleRelRootL, kneeL, stanceWeightL > 0.5f, kneeLIncreasing, pelvisYaw);
            ApplySingleAnkle(AnkleR, _restAnkleRelRootR, kneeR, (1f - stanceWeightL) > 0.5f, kneeRIncreasing, pelvisYaw);

            _prevKneeL = kneeL;
            _prevKneeR = kneeR;
            _hasPrevKnee = true;
        }

        private void ApplySingleAnkle(
            Transform ankle,
            Quaternion restAnkleRelRoot,
            float kneeDeg,
            bool isStance,
            bool kneeIncreasing,
            float pelvisYaw)
        {
            if (ankle == null) return;

            Quaternion flatTarget = Quaternion.AngleAxis(pelvisYaw, Vector3.up) * _restRootWorldRot * restAnkleRelRoot;

            float plantarDeg;
            if (isStance)
            {
                float t = Mathf.InverseLerp(12f, 35f, kneeDeg);
                float smooth = t * t * (3f - 2f * t);
                plantarDeg = Mathf.Lerp(0f, 15f, smooth);
            }
            else
            {
                plantarDeg = kneeIncreasing ? 10f : -5f;
            }

            ankle.rotation = flatTarget * Quaternion.AngleAxis(plantarDeg * ankleAxisSign, Vector3.right);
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
    }
}
