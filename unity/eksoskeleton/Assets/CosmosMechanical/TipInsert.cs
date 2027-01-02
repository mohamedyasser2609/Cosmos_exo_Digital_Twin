using UnityEngine;
using CosmosBionics.DigitalTwin;

namespace Cosmos.Mechanical
{
    // Visual slip joint and co-located contact proxy for the clinic's flat Y=0 surface.
    // Only retract the insert, never pull a swinging crutch down or move the arm.
    [DefaultExecutionOrder(300)]
    public sealed class TipInsert : MonoBehaviour
    {
        Vector3 rest;
        ExoRagdollController physicsRig;

        void Awake()
        {
            rest=transform.localPosition;
            physicsRig=GetComponentInParent<ExoRagdollController>();
            Adjust();
        }

        void FixedUpdate() => Follow();
        void LateUpdate() => Follow();
        void Follow()
        {
            if(!physicsRig || !physicsRig.IsRagdoll)Adjust();
        }

        void Adjust()
        {
            var basePoint=transform.parent.TransformPoint(rest);
            var axis=transform.forward;
            if(axis.y<.5f)return;
            float travel=Mathf.Clamp((.019f-basePoint.y)/axis.y,0,.15f);
            transform.position=basePoint+travel*axis;
        }
    }
}
