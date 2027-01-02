using System;
using System.Collections;
using System.Collections.Generic;
using UnityEngine;

namespace CosmosBionics.DigitalTwin
{
    public enum ExoFallResponse
    {
        ProtectiveCrouch,
        PassiveCollapse,
        LockedJoints
    }

    /// <summary>
    /// Full physics ragdoll controller for the Cosmos Bionics exoskeleton + human model.
    /// Uses de Leva + exoskeleton segment masses, anatomically limited ConfigurableJoints,
    /// tracked kinematic momentum handoff, 150 ms protective arm-extension reflex, impact
    /// telemetry, and smooth posture restoration.
    /// </summary>
    public class ExoRagdollController : MonoBehaviour
    {
        [Header("Ragdoll Settings")]
        [Tooltip("Flip if knees hyperextend during falls (Unity ConfigurableJoint angle = -local angle).")]
        public bool jointAngleSignInverted = true;

        public bool IsRagdoll { get; private set; }
        public bool IsSettled { get; private set; }
        public bool IsRestoring { get; private set; }
        public string FirstContactSegment { get; private set; } = "None";
        public float PeakImpactSpeed { get; private set; }
        public float TrunkImpactSpeed { get; private set; }
        public float TimeToFirstContact { get; private set; }

        public Vector3 TorsoCenterOfMass => _rootBody != null ? _rootBody.worldCenterOfMass : transform.position + new Vector3(0f, 0.95f, 0f);

        private struct BodyRecord
        {
            public Transform Transform;
            public Rigidbody Body;
            public Vector3 PrevWorldPos;
            public Quaternion PrevWorldRot;
            public Vector3 TrackedLinearVel;
            public Vector3 TrackedAngularVel;
            public bool HasPrev;
        }

        private struct JointRecord
        {
            public ConfigurableJoint Joint;
            public Quaternion StartLocalRot;
        }

        private struct RestTransform
        {
            public Transform Transform;
            public Vector3 LocalPosition;
            public Quaternion LocalRotation;
        }

        private readonly List<BodyRecord> _bodies = new List<BodyRecord>();
        private readonly List<Collider> _ragdollColliders = new List<Collider>();
        private readonly HashSet<Collider> _ragdollColliderSet = new HashSet<Collider>();
        private readonly List<RestTransform> _restSegments = new List<RestTransform>();

        private Rigidbody _rootBody;
        private Rigidbody _kneeLBody;
        private Rigidbody _kneeRBody;
        private Rigidbody _ankleLBody;
        private Rigidbody _ankleRBody;

        private JointRecord _hipLJoint;
        private JointRecord _hipRJoint;
        private JointRecord _kneeLJoint;
        private JointRecord _kneeRJoint;
        private JointRecord _ankleLJoint;
        private JointRecord _ankleRJoint;
        private JointRecord _armLJoint;
        private JointRecord _armRJoint;

        private Transform _kneeLTransform;
        private Transform _kneeRTransform;
        private Quaternion _kneeLRestLocal = Quaternion.identity;
        private Quaternion _kneeRRestLocal = Quaternion.identity;

        private float _hipAxisSign = -1f;
        private float _kneeAxisSign = 1f;
        private bool _built;
        private float _fallStartTime;
        private float _settleAccum;
        private bool _hasFirstContact;
        private bool _hyperextChecked;
        private Coroutine _armReflexCoroutine;
        private Coroutine _restoreCoroutine;

        public void Build(ExoTelemetryPlayer player, HumanGaitSecondaryMotion secondary)
        {
            if (_built || player == null || secondary == null) return;
            _built = true;

            Time.fixedDeltaTime = 0.01f;
            _hipAxisSign = player.hipAxisSign;
            _kneeAxisSign = player.kneeAxisSign;

            _kneeLTransform = player.kneeL;
            _kneeRTransform = player.kneeR;
            if (_kneeLTransform != null) _kneeLRestLocal = _kneeLTransform.localRotation;
            if (_kneeRTransform != null) _kneeRRestLocal = _kneeRTransform.localRotation;

            // Record rest local transforms for smooth restore
            RecordRestSegment(player.hipL);
            RecordRestSegment(player.hipR);
            RecordRestSegment(player.kneeL);
            RecordRestSegment(player.kneeR);
            RecordRestSegment(secondary.AnkleL);
            RecordRestSegment(secondary.AnkleR);
            RecordRestSegment(secondary.ArmPivotL);
            RecordRestSegment(secondary.ArmPivotR);
            RecordRestSegment(secondary.UpperBody);

            // Create Rigidbodies with de Leva + exoskeleton masses (kg)
            _rootBody = AddSegmentBody(transform, "Trunk", 58.0f, continuous: true);
            Rigidbody hipLBody = AddSegmentBody(player.hipL, "Thigh_L", 13.0f, continuous: false);
            Rigidbody hipRBody = AddSegmentBody(player.hipR, "Thigh_R", 13.0f, continuous: false);
            _kneeLBody = AddSegmentBody(player.kneeL, "Shank_L", 4.8f, continuous: false);
            _kneeRBody = AddSegmentBody(player.kneeR, "Shank_R", 4.8f, continuous: false);
            _ankleLBody = AddSegmentBody(secondary.AnkleL, "Foot_L", 2.0f, continuous: true);
            _ankleRBody = AddSegmentBody(secondary.AnkleR, "Foot_R", 2.0f, continuous: true);
            Rigidbody armLBody = AddSegmentBody(secondary.ArmPivotL, "Arm_L", 2.5f, continuous: false);
            Rigidbody armRBody = AddSegmentBody(secondary.ArmPivotR, "Arm_R", 2.5f, continuous: false);

            // Build world-space collider proxies
            BuildTorsoCollider(player, secondary);
            if(GetComponent<Cosmos.Biomechanics.GaitLab>())
                CreateCapsuleProxy(secondary.UpperBody,"Head",transform.position+Vector3.up*1.54f,
                    transform.position+Vector3.up*1.64f,.105f);
            if (player.hipL != null && player.kneeL != null)
                CreateCapsuleProxy(player.hipL, "Col_Thigh_L", player.hipL.position, player.kneeL.position, 0.075f);
            if (player.hipR != null && player.kneeR != null)
                CreateCapsuleProxy(player.hipR, "Col_Thigh_R", player.hipR.position, player.kneeR.position, 0.075f);
            if (player.kneeL != null && secondary.AnkleL != null)
                CreateCapsuleProxy(player.kneeL, "Col_Shank_L", player.kneeL.position, secondary.AnkleL.position, 0.055f);
            if (player.kneeR != null && secondary.AnkleR != null)
                CreateCapsuleProxy(player.kneeR, "Col_Shank_R", player.kneeR.position, secondary.AnkleR.position, 0.055f);

            BuildFootCollider(secondary.AnkleL, "Col_Foot_L");
            BuildFootCollider(secondary.AnkleR, "Col_Foot_R");
            BuildArmCrutchCollider(secondary.ArmPivotL, "L");
            BuildArmCrutchCollider(secondary.ArmPivotR, "R");

            // Ignore self-collisions among all ragdoll colliders
            for (int i = 0; i < _ragdollColliders.Count; i++)
            {
                for (int j = i + 1; j < _ragdollColliders.Count; j++)
                {
                    if (_ragdollColliders[i] != null && _ragdollColliders[j] != null)
                    {
                        Physics.IgnoreCollision(_ragdollColliders[i], _ragdollColliders[j], true);
                    }
                }
            }

            // Create anatomically limited ConfigurableJoints at rest pose
            float hipPhiFlex = 115f * _hipAxisSign;
            float hipPhiExt = -20f * _hipAxisSign;
            _hipLJoint = CreateJoint(player.hipL, _rootBody, hipPhiFlex, hipPhiExt, 15f, 12f);
            _hipRJoint = CreateJoint(player.hipR, _rootBody, hipPhiFlex, hipPhiExt, 15f, 12f);

            _kneeLJoint = CreateJoint(player.kneeL, hipLBody, -2f * _kneeAxisSign, 125f * _kneeAxisSign, 3f, 3f);
            _kneeRJoint = CreateJoint(player.kneeR, hipRBody, -2f * _kneeAxisSign, 125f * _kneeAxisSign, 3f, 3f);

            _ankleLJoint = CreateJoint(secondary.AnkleL, _kneeLBody, -20f, 35f, 8f, 8f);
            _ankleRJoint = CreateJoint(secondary.AnkleR, _kneeRBody, -20f, 35f, 8f, 8f);

            float armPhiFwd = 100f * _hipAxisSign;
            float armPhiBack = -30f * _hipAxisSign;
            _armLJoint = CreateJoint(secondary.ArmPivotL, _rootBody, armPhiFwd, armPhiBack, 35f, 25f);
            _armRJoint = CreateJoint(secondary.ArmPivotR, _rootBody, armPhiFwd, armPhiBack, 35f, 25f);
        }

        private void RecordRestSegment(Transform t)
        {
            if (t == null) return;
            _restSegments.Add(new RestTransform
            {
                Transform = t,
                LocalPosition = t.localPosition,
                LocalRotation = t.localRotation
            });
        }

        private Rigidbody AddSegmentBody(Transform target, string segmentName, float massKg, bool continuous)
        {
            if (target == null) return null;

            Rigidbody rb = target.GetComponent<Rigidbody>();
            if (rb == null) rb = target.gameObject.AddComponent<Rigidbody>();

            rb.mass = massKg;
            rb.isKinematic = true;
            rb.interpolation = RigidbodyInterpolation.None;
            rb.solverIterations = 20;
            rb.solverVelocityIterations = 8;
            rb.maxDepenetrationVelocity = 1.5f;
            rb.collisionDetectionMode = continuous ? CollisionDetectionMode.ContinuousDynamic : CollisionDetectionMode.Discrete;
            rb.linearDamping = 0.05f;
            rb.angularDamping = 0.3f;

            RagdollImpactProbe probe = target.GetComponent<RagdollImpactProbe>();
            if (probe == null) probe = target.gameObject.AddComponent<RagdollImpactProbe>();
            probe.controller = this;
            probe.segmentName = segmentName;

            _bodies.Add(new BodyRecord
            {
                Transform = target,
                Body = rb,
                PrevWorldPos = target.position,
                PrevWorldRot = target.rotation,
                HasPrev = false
            });

            return rb;
        }

        private void BuildTorsoCollider(ExoTelemetryPlayer player, HumanGaitSecondaryMotion secondary)
        {
            if (secondary.UpperBody == null) return;

            Renderer[] allRenderers = GetComponentsInChildren<Renderer>(true);
            bool hasBounds = false;
            Bounds bounds = default;

            for (int i = 0; i < allRenderers.Length; i++)
            {
                Renderer r = allRenderers[i];
                if (r == null) continue;
                Transform rt = r.transform;
                if (IsDescendantOf(rt, player.hipL) || IsDescendantOf(rt, player.hipR)) continue;
                if (IsDescendantOf(rt, secondary.ArmPivotL) || IsDescendantOf(rt, secondary.ArmPivotR)) continue;

                if (!hasBounds)
                {
                    bounds = r.bounds;
                    hasBounds = true;
                }
                else
                {
                    bounds.Encapsulate(r.bounds);
                }
            }

            if (!hasBounds) return;

            float minY = bounds.min.y;
            if (player.hipL != null)
            {
                minY = Mathf.Max(minY, player.hipL.position.y - 0.08f);
            }
            float maxY = bounds.max.y;
            Vector3 center = new Vector3(bounds.center.x, 0.5f * (minY + maxY), bounds.center.z);
            Vector3 size = new Vector3(
                Mathf.Min(bounds.size.x, 0.40f),
                Mathf.Max(0.25f, maxY - minY),
                Mathf.Min(bounds.size.z, 0.34f));

            CreateBoxProxy(secondary.UpperBody, "Col_Torso", center, size, Quaternion.identity);
        }

        private void BuildFootCollider(Transform ankle, string colName)
        {
            if (ankle == null) return;
            Renderer[] rends = ankle.GetComponentsInChildren<Renderer>(true);
            if (rends.Length == 0)
            {
                CreateBoxProxy(ankle, colName, ankle.position + new Vector3(0f, -0.04f, 0.04f), new Vector3(0.11f, 0.08f, 0.26f), Quaternion.identity);
                return;
            }

            Bounds b = rends[0].bounds;
            for (int i = 1; i < rends.Length; i++)
            {
                if (rends[i] != null) b.Encapsulate(rends[i].bounds);
            }
            CreateBoxProxy(ankle, colName, b.center, b.size, Quaternion.identity);
        }

        private void BuildArmCrutchCollider(Transform armPivot, string side)
        {
            if (armPivot == null) return;

            Transform hand = FindChildRecursive(armPivot, $"Arm_Hand_{side}");
            if (hand == null) hand = FindChildRecursive(armPivot, $"Crutch_Grip_{side}");
            Vector3 endWorld = hand != null ? hand.position : armPivot.position + Vector3.down * 0.56f;

            var pole=armPivot.Find("Crutch_Ctrl_"+side);
            if(pole && GetComponent<Cosmos.Biomechanics.GaitLab>())
            {
                var tip=pole.TransformPoint(new Vector3(0,.00367f,.019f));
                var cuff=tip+pole.rotation*new Vector3(side=="L"?.036f:-.036f,.40833f,1.164f);
                var grip=tip+pole.rotation*new Vector3(0,.255f,.931f);
                CreateCapsuleProxy(armPivot,"Upper_"+side,armPivot.position,cuff,.055f);
                CreateCapsuleProxy(pole,"Cuff_"+side,cuff,grip,.049f);
                CreateCapsuleProxy(pole,"Shaft_"+side,grip,tip,.019f);
                return;
            }
            CreateCapsuleProxy(armPivot, $"Col_Arm_{side}", armPivot.position, endWorld, 0.045f);
        }

        private float GetUniformLossyScale(GameObject go)
        {
            Vector3 ls = go.transform.lossyScale;
            float sx = Mathf.Abs(ls.x);
            float sy = Mathf.Abs(ls.y);
            float sz = Mathf.Abs(ls.z);
            float maxS = Mathf.Max(sx, Mathf.Max(sy, sz));
            float minS = Mathf.Min(sx, Mathf.Min(sy, sz));
            if (maxS > 1e-5f && (maxS - minS) / maxS > 0.01f)
            {
                Debug.LogWarning($"[ExoRagdoll] Non-uniform lossyScale on {go.name}: {ls}");
            }
            return Mathf.Max(sx, 1e-4f);
        }

        private void CreateCapsuleProxy(Transform parent, string proxyName, Vector3 worldA, Vector3 worldB, float worldRadius)
        {
            Vector3 diff = worldB - worldA;
            float len = diff.magnitude;
            if (len < 0.01f) return;

            var go = new GameObject(proxyName);
            go.transform.SetParent(parent, false);
            go.transform.position = 0.5f * (worldA + worldB);
            go.transform.rotation = Quaternion.FromToRotation(Vector3.up, diff / len);
            go.transform.localScale = Vector3.one;

            float s = GetUniformLossyScale(go);
            var cap = go.AddComponent<CapsuleCollider>();
            cap.direction = 1;
            cap.radius = worldRadius / s;
            cap.height = (len + 2f * worldRadius) / s;

            RegisterCollider(cap);
        }

        private void CreateBoxProxy(Transform parent, string proxyName, Vector3 worldCenter, Vector3 worldSize, Quaternion worldRot)
        {
            var go = new GameObject(proxyName);
            go.transform.SetParent(parent, false);
            go.transform.position = worldCenter;
            go.transform.rotation = worldRot;
            go.transform.localScale = Vector3.one;

            float s = GetUniformLossyScale(go);
            var box = go.AddComponent<BoxCollider>();
            box.center = Vector3.zero;
            box.size = worldSize / s;

            RegisterCollider(box);
        }

        private void RegisterCollider(Collider col)
        {
            if (col == null) return;
            _ragdollColliders.Add(col);
            _ragdollColliderSet.Add(col);
        }

        private JointRecord CreateJoint(
            Transform child,
            Rigidbody parentBody,
            float phiA,
            float phiB,
            float yLimitDeg,
            float zLimitDeg)
        {
            if (child == null || parentBody == null) return default;

            ConfigurableJoint j = child.GetComponent<ConfigurableJoint>();
            if (j == null) j = child.gameObject.AddComponent<ConfigurableJoint>();

            j.connectedBody = parentBody;
            j.anchor = Vector3.zero;
            j.autoConfigureConnectedAnchor = true;
            j.axis = Vector3.right;
            j.secondaryAxis = Vector3.up;

            j.xMotion = ConfigurableJointMotion.Locked;
            j.yMotion = ConfigurableJointMotion.Locked;
            j.zMotion = ConfigurableJointMotion.Locked;
            j.angularXMotion = ConfigurableJointMotion.Limited;
            j.angularYMotion = ConfigurableJointMotion.Limited;
            j.angularZMotion = ConfigurableJointMotion.Limited;

            SetXLimits(j, phiA, phiB);
            j.angularYLimit = new SoftJointLimit { limit = yLimitDeg };
            j.angularZLimit = new SoftJointLimit { limit = zLimitDeg };

            j.rotationDriveMode = RotationDriveMode.Slerp;
            j.enableCollision = false;
            if(GetComponent<Cosmos.Biomechanics.GaitLab>())
            {
                j.projectionMode=JointProjectionMode.PositionAndRotation;
                j.projectionDistance=.006f;
                j.projectionAngle=4;
                child.GetComponent<Rigidbody>().solverIterations=24;
            }

            return new JointRecord
            {
                Joint = j,
                StartLocalRot = child.localRotation
            };
        }

        private void SetXLimits(ConfigurableJoint j, float phiA, float phiB)
        {
            float s = jointAngleSignInverted ? -1f : 1f;
            float a = s * phiA;
            float b = s * phiB;
            j.lowAngularXLimit = new SoftJointLimit { limit = Mathf.Min(a, b) };
            j.highAngularXLimit = new SoftJointLimit { limit = Mathf.Max(a, b) };
        }

        private static void SetTargetRotationLocal(ConfigurableJoint j, Quaternion targetLocal, Quaternion startLocal)
        {
            if (j == null) return;
            Vector3 right = j.axis;
            Vector3 fwd = Vector3.Cross(j.axis, j.secondaryAxis).normalized;
            Vector3 up = Vector3.Cross(fwd, right).normalized;
            Quaternion w2j = Quaternion.LookRotation(fwd, up);
            Quaternion r = Quaternion.Inverse(w2j);
            r *= Quaternion.Inverse(targetLocal) * startLocal;
            r *= w2j;
            j.targetRotation = r;
        }

        private static void SetDrive(ConfigurableJoint j, float spring, float damper, float maxForce)
        {
            if (j == null) return;
            j.slerpDrive = new JointDrive
            {
                positionSpring = spring,
                positionDamper = damper,
                maximumForce = maxForce
            };
        }

        private void LateUpdate()
        {
            if (!_built) return;

            if (!IsRagdoll && !IsRestoring)
            {
                float dt = Time.deltaTime;
                if (dt > 1e-5f)
                {
                    for (int i = 0; i < _bodies.Count; i++)
                    {
                        BodyRecord rec = _bodies[i];
                        if (rec.Transform == null) continue;

                        Vector3 pos = rec.Transform.position;
                        Quaternion rot = rec.Transform.rotation;
                        if (rec.HasPrev)
                        {
                            rec.TrackedLinearVel = (pos - rec.PrevWorldPos) / dt;
                            Quaternion dq = rot * Quaternion.Inverse(rec.PrevWorldRot);
                            dq.ToAngleAxis(out float angDeg, out Vector3 axis);
                            if (angDeg > 180f) angDeg -= 360f;
                            if (axis.sqrMagnitude > 0.0001f && !float.IsNaN(angDeg))
                            {
                                rec.TrackedAngularVel = axis.normalized * (angDeg * Mathf.Deg2Rad / dt);
                            }
                            else
                            {
                                rec.TrackedAngularVel = Vector3.zero;
                            }
                        }

                        rec.PrevWorldPos = pos;
                        rec.PrevWorldRot = rot;
                        rec.HasPrev = true;
                        _bodies[i] = rec;
                    }
                }
            }
            else if (IsRagdoll && !IsSettled)
            {
                bool allSlow = true;
                for (int i = 0; i < _bodies.Count; i++)
                {
                    Rigidbody rb = _bodies[i].Body;
                    if (rb == null) continue;
                    if (rb.linearVelocity.magnitude >= 0.08f || rb.angularVelocity.magnitude >= 0.4f)
                    {
                        allSlow = false;
                        break;
                    }
                }

                if (allSlow) _settleAccum += Time.deltaTime;
                else _settleAccum = 0f;

                if (_settleAccum >= 0.8f || (Time.time - _fallStartTime) >= 6.0f)
                {
                    IsSettled = true;
                    RunKneeHyperextensionSelfCheck();
                }
            }
        }

        private void RunKneeHyperextensionSelfCheck()
        {
            if (_hyperextChecked) return;
            _hyperextChecked = true;

            CheckSingleKnee(_kneeLTransform, _kneeLRestLocal);
            CheckSingleKnee(_kneeRTransform, _kneeRRestLocal);
        }

        private void CheckSingleKnee(Transform knee, Quaternion restLocal)
        {
            if (knee == null) return;
            Quaternion rel = Quaternion.Inverse(restLocal) * knee.localRotation;
            Vector3 eul = rel.eulerAngles;
            float phiX = eul.x > 180f ? eul.x - 360f : eul.x;
            if (phiX * _kneeAxisSign < -10f)
            {
                Debug.LogWarning("[ExoRagdoll] Knee hyperextension detected — toggle jointAngleSignInverted in the Inspector");
            }
        }

        public void BeginFall(bool trippedLeft, bool footArrested, float pitchRateRad, ExoFallResponse resp)
        {
            if (!_built) return;

            if (_restoreCoroutine != null)
            {
                StopCoroutine(_restoreCoroutine);
                _restoreCoroutine = null;
            }
            if (_armReflexCoroutine != null)
            {
                StopCoroutine(_armReflexCoroutine);
                _armReflexCoroutine = null;
            }

            IsRestoring = false;
            IsRagdoll = true;
            IsSettled = false;
            _hyperextChecked = false;
            _settleAccum = 0f;
            _fallStartTime = Time.time;

            FirstContactSegment = "None";
            PeakImpactSpeed = 0f;
            TrunkImpactSpeed = 0f;
            TimeToFirstContact = 0f;
            _hasFirstContact = false;

            // Update joint limits in case jointAngleSignInverted was toggled in Inspector
            float hipPhiFlex = 115f * _hipAxisSign;
            float hipPhiExt = -20f * _hipAxisSign;
            if (_hipLJoint.Joint != null) SetXLimits(_hipLJoint.Joint, hipPhiFlex, hipPhiExt);
            if (_hipRJoint.Joint != null) SetXLimits(_hipRJoint.Joint, hipPhiFlex, hipPhiExt);
            if (_kneeLJoint.Joint != null) SetXLimits(_kneeLJoint.Joint, -2f * _kneeAxisSign, 125f * _kneeAxisSign);
            if (_kneeRJoint.Joint != null) SetXLimits(_kneeRJoint.Joint, -2f * _kneeAxisSign, 125f * _kneeAxisSign);
            if (_ankleLJoint.Joint != null) SetXLimits(_ankleLJoint.Joint, -20f, 35f);
            if (_ankleRJoint.Joint != null) SetXLimits(_ankleRJoint.Joint, -20f, 35f);
            if (_armLJoint.Joint != null) SetXLimits(_armLJoint.Joint, 100f * _hipAxisSign, -30f * _hipAxisSign);
            if (_armRJoint.Joint != null) SetXLimits(_armRJoint.Joint, 100f * _hipAxisSign, -30f * _hipAxisSign);

            // Switch all bodies to dynamic and hand off tracked momentum
            for (int i = 0; i < _bodies.Count; i++)
            {
                BodyRecord rec = _bodies[i];
                if (rec.Body == null) continue;
                rec.Body.isKinematic = false;
                rec.Body.interpolation = RigidbodyInterpolation.Interpolate;
                rec.Body.linearVelocity = rec.TrackedLinearVel;
                rec.Body.angularVelocity = rec.TrackedAngularVel;
            }

            if (_rootBody != null)
            {
                float effPitchRate = Mathf.Max(pitchRateRad, 2.4f);
                _rootBody.angularVelocity += new Vector3(effPitchRate, 0f, 0f);
                if (_rootBody.linearVelocity.z < 1.1f)
                {
                    _rootBody.linearVelocity += new Vector3(0f, 0f, 1.1f - _rootBody.linearVelocity.z);
                }
            }

            if (footArrested)
            {
                Rigidbody arrestedAnkle = trippedLeft ? _ankleLBody : _ankleRBody;
                Rigidbody arrestedKnee = trippedLeft ? _kneeLBody : _kneeRBody;
                if (arrestedAnkle != null)
                {
                    Vector3 v = arrestedAnkle.linearVelocity;
                    arrestedAnkle.linearVelocity = new Vector3(0f, v.y, 0f);
                }
                if (arrestedKnee != null)
                {
                    Vector3 v = arrestedKnee.linearVelocity;
                    arrestedKnee.linearVelocity = new Vector3(0f, v.y, 0f);
                }
            }

            ApplyLegDrives(resp);

            // Arms start relaxed, then fire protective extension reflex after 150 ms human latency
            SetDrive(_armLJoint.Joint, 10f, 2f, 40f);
            SetDrive(_armRJoint.Joint, 10f, 2f, 40f);
            SetTargetRotationLocal(_armLJoint.Joint, _armLJoint.StartLocalRot, _armLJoint.StartLocalRot);
            SetTargetRotationLocal(_armRJoint.Joint, _armRJoint.StartLocalRot, _armRJoint.StartLocalRot);

            _armReflexCoroutine = StartCoroutine(ArmProtectiveReflexCoroutine());
        }

        private void ApplyLegDrives(ExoFallResponse resp)
        {
            switch (resp)
            {
                case ExoFallResponse.PassiveCollapse:
                    ApplyJointTargetAndDrive(_hipLJoint, _hipLJoint.StartLocalRot, 15f, 3f, 1000f);
                    ApplyJointTargetAndDrive(_hipRJoint, _hipRJoint.StartLocalRot, 15f, 3f, 1000f);
                    ApplyJointTargetAndDrive(_kneeLJoint, _kneeLJoint.StartLocalRot, 15f, 3f, 1000f);
                    ApplyJointTargetAndDrive(_kneeRJoint, _kneeRJoint.StartLocalRot, 15f, 3f, 1000f);
                    ApplyJointTargetAndDrive(_ankleLJoint, _ankleLJoint.StartLocalRot, 15f, 3f, 1000f);
                    ApplyJointTargetAndDrive(_ankleRJoint, _ankleRJoint.StartLocalRot, 15f, 3f, 1000f);
                    break;

                case ExoFallResponse.ProtectiveCrouch:
                    Quaternion hipTargetL = _hipLJoint.StartLocalRot * Quaternion.AngleAxis(45f * _hipAxisSign, Vector3.right);
                    Quaternion hipTargetR = _hipRJoint.StartLocalRot * Quaternion.AngleAxis(45f * _hipAxisSign, Vector3.right);
                    Quaternion kneeTargetL = _kneeLJoint.StartLocalRot * Quaternion.AngleAxis(75f * _kneeAxisSign, Vector3.right);
                    Quaternion kneeTargetR = _kneeRJoint.StartLocalRot * Quaternion.AngleAxis(75f * _kneeAxisSign, Vector3.right);
                    Quaternion ankleTargetL = _ankleLJoint.StartLocalRot * Quaternion.AngleAxis(-10f, Vector3.right);
                    Quaternion ankleTargetR = _ankleRJoint.StartLocalRot * Quaternion.AngleAxis(-10f, Vector3.right);

                    ApplyJointTargetAndDrive(_hipLJoint, hipTargetL, 85f, 12f, 55f);
                    ApplyJointTargetAndDrive(_hipRJoint, hipTargetR, 85f, 12f, 55f);
                    ApplyJointTargetAndDrive(_kneeLJoint, kneeTargetL, 85f, 12f, 55f);
                    ApplyJointTargetAndDrive(_kneeRJoint, kneeTargetR, 85f, 12f, 55f);
                    ApplyJointTargetAndDrive(_ankleLJoint, ankleTargetL, 65f, 10f, 40f);
                    ApplyJointTargetAndDrive(_ankleRJoint, ankleTargetR, 65f, 10f, 40f);
                    break;

                case ExoFallResponse.LockedJoints:
                    ApplyJointTargetAndDrive(_hipLJoint, _hipLJoint.Joint != null ? _hipLJoint.Joint.transform.localRotation : Quaternion.identity, 1200f, 80f, 160f);
                    ApplyJointTargetAndDrive(_hipRJoint, _hipRJoint.Joint != null ? _hipRJoint.Joint.transform.localRotation : Quaternion.identity, 1200f, 80f, 160f);
                    ApplyJointTargetAndDrive(_kneeLJoint, _kneeLJoint.Joint != null ? _kneeLJoint.Joint.transform.localRotation : Quaternion.identity, 1200f, 80f, 160f);
                    ApplyJointTargetAndDrive(_kneeRJoint, _kneeRJoint.Joint != null ? _kneeRJoint.Joint.transform.localRotation : Quaternion.identity, 1200f, 80f, 160f);
                    ApplyJointTargetAndDrive(_ankleLJoint, _ankleLJoint.Joint != null ? _ankleLJoint.Joint.transform.localRotation : Quaternion.identity, 1200f, 80f, 160f);
                    ApplyJointTargetAndDrive(_ankleRJoint, _ankleRJoint.Joint != null ? _ankleRJoint.Joint.transform.localRotation : Quaternion.identity, 1200f, 80f, 160f);
                    break;
            }
        }

        private static void ApplyJointTargetAndDrive(JointRecord rec, Quaternion targetLocal, float spring, float damper, float maxForce)
        {
            if (rec.Joint == null) return;
            SetTargetRotationLocal(rec.Joint, targetLocal, rec.StartLocalRot);
            SetDrive(rec.Joint, spring, damper, maxForce);
        }

        private IEnumerator ArmProtectiveReflexCoroutine()
        {
            yield return new WaitForSeconds(0.15f);
            if (!IsRagdoll) yield break;

            Quaternion armTargetL = _armLJoint.StartLocalRot * Quaternion.AngleAxis(65f * _hipAxisSign, Vector3.right);
            Quaternion armTargetR = _armRJoint.StartLocalRot * Quaternion.AngleAxis(65f * _hipAxisSign, Vector3.right);
            ApplyJointTargetAndDrive(_armLJoint, armTargetL, 120f, 12f, 60f);
            ApplyJointTargetAndDrive(_armRJoint, armTargetR, 120f, 12f, 60f);
            _armReflexCoroutine = null;
        }

        public bool IsRagdollCollider(Collider col)
        {
            return col != null && _ragdollColliderSet.Contains(col);
        }

        public void ReportImpact(string segmentName, float speedMps)
        {
            if (!IsRagdoll || speedMps < 0.05f) return;

            if (!_hasFirstContact)
            {
                _hasFirstContact = true;
                FirstContactSegment = segmentName;
                TimeToFirstContact = Mathf.Max(0f, Time.time - _fallStartTime);
            }

            if (speedMps > PeakImpactSpeed)
            {
                PeakImpactSpeed = speedMps;
            }

            if (string.Equals(segmentName, "Trunk", StringComparison.Ordinal) && speedMps > TrunkImpactSpeed)
            {
                TrunkImpactSpeed = speedMps;
            }
        }

        public void ClearImpactMetrics()
        {
            FirstContactSegment = "None";
            PeakImpactSpeed = 0f;
            TrunkImpactSpeed = 0f;
            TimeToFirstContact = 0f;
            _hasFirstContact = false;
        }

        public void BeginRestore(float duration, Vector3 targetRootPos, Quaternion targetRootRot, Action onDone)
        {
            if (!_built)
            {
                onDone?.Invoke();
                return;
            }

            if (_armReflexCoroutine != null)
            {
                StopCoroutine(_armReflexCoroutine);
                _armReflexCoroutine = null;
            }
            if (_restoreCoroutine != null)
            {
                StopCoroutine(_restoreCoroutine);
                _restoreCoroutine = null;
            }

            IsRestoring = true;
            _restoreCoroutine = StartCoroutine(RestoreRoutine(Mathf.Max(0.1f, duration), targetRootPos, targetRootRot, onDone));
        }

        private IEnumerator RestoreRoutine(float duration, Vector3 targetRootPos, Quaternion targetRootRot, Action onDone)
        {
            Vector3 startRootPos = transform.position;
            Quaternion startRootRot = transform.localRotation;

            Vector3[] startSegPos = new Vector3[_restSegments.Count];
            Quaternion[] startSegRot = new Quaternion[_restSegments.Count];
            for (int i = 0; i < _restSegments.Count; i++)
            {
                Transform t = _restSegments[i].Transform;
                if (t != null)
                {
                    startSegPos[i] = t.localPosition;
                    startSegRot[i] = t.localRotation;
                }
            }

            for (int i = 0; i < _bodies.Count; i++)
            {
                BodyRecord rec = _bodies[i];
                if (rec.Body == null) continue;
                rec.Body.isKinematic = true;
                rec.Body.interpolation = RigidbodyInterpolation.None;
                rec.HasPrev = false;
                _bodies[i] = rec;
            }

            float elapsed = 0f;
            while (elapsed < duration)
            {
                elapsed += Time.deltaTime;
                float u = Mathf.Clamp01(elapsed / duration);
                float smooth = u * u * (3f - 2f * u);

                transform.position = Vector3.Lerp(startRootPos, targetRootPos, smooth);
                transform.localRotation = Quaternion.Slerp(startRootRot, targetRootRot, smooth);

                for (int i = 0; i < _restSegments.Count; i++)
                {
                    Transform t = _restSegments[i].Transform;
                    if (t == null) continue;
                    t.localPosition = Vector3.Lerp(startSegPos[i], _restSegments[i].LocalPosition, smooth);
                    t.localRotation = Quaternion.Slerp(startSegRot[i], _restSegments[i].LocalRotation, smooth);
                }

                yield return null;
            }

            transform.position = targetRootPos;
            transform.localRotation = targetRootRot;
            for (int i = 0; i < _restSegments.Count; i++)
            {
                Transform t = _restSegments[i].Transform;
                if (t == null) continue;
                t.localPosition = _restSegments[i].LocalPosition;
                t.localRotation = _restSegments[i].LocalRotation;
            }

            IsRagdoll = false;
            IsSettled = false;
            IsRestoring = false;
            ClearImpactMetrics();
            _restoreCoroutine = null;
            onDone?.Invoke();
        }

        public void ForceImmediateKinematicReset()
        {
            if (!_built) return;

            if (_armReflexCoroutine != null)
            {
                StopCoroutine(_armReflexCoroutine);
                _armReflexCoroutine = null;
            }
            if (_restoreCoroutine != null)
            {
                StopCoroutine(_restoreCoroutine);
                _restoreCoroutine = null;
            }

            for (int i = 0; i < _bodies.Count; i++)
            {
                BodyRecord rec = _bodies[i];
                if (rec.Body == null) continue;
                rec.Body.isKinematic = true;
                rec.Body.interpolation = RigidbodyInterpolation.None;
                rec.HasPrev = false;
                _bodies[i] = rec;
            }

            for (int i = 0; i < _restSegments.Count; i++)
            {
                Transform t = _restSegments[i].Transform;
                if (t == null) continue;
                t.localPosition = _restSegments[i].LocalPosition;
                t.localRotation = _restSegments[i].LocalRotation;
            }

            IsRagdoll = false;
            IsSettled = false;
            IsRestoring = false;
            ClearImpactMetrics();
        }

        private static bool IsDescendantOf(Transform candidate, Transform ancestor)
        {
            if (candidate == null || ancestor == null) return false;
            Transform cur = candidate;
            while (cur != null)
            {
                if (cur == ancestor) return true;
                cur = cur.parent;
            }
            return false;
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
