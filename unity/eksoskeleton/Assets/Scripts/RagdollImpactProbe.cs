using UnityEngine;

namespace CosmosBionics.DigitalTwin
{
    /// <summary>
    /// Collision sensor attached to each ragdoll Rigidbody segment to report
    /// environment impact speeds to ExoRagdollController.
    /// </summary>
    public class RagdollImpactProbe : MonoBehaviour
    {
        public ExoRagdollController controller;
        public string segmentName;

        private void OnCollisionEnter(Collision collision)
        {
            if (controller == null || !controller.IsRagdoll || collision == null) return;
            if (collision.collider != null && controller.IsRagdollCollider(collision.collider)) return;

            controller.ReportImpact(segmentName, collision.relativeVelocity.magnitude);
        }
    }
}
