using System;
using System.Collections.Generic;
using UnityEngine;

namespace CosmosBionics.DigitalTwin
{
    /// <summary>
    /// Configurable inverted-pendulum + Extrapolated Centre of Mass (XCoM, Hof 2005)
    /// biomechanical balance parameters (75 kg human + 23 kg exoskeleton = 98 kg default).
    /// </summary>
    [Serializable]
    public class BalanceSettings
    {
        public float g = 9.81f;
        public float comHeightM = 1.0f;
        public float bodyMassKg = 98.0f;
        public float maxRecoveryTorqueNm = 140.0f;
        public float kp = 40.0f;
        public float kd = 9.0f;
        public float criticalPitchDeg = 20.0f;
        public float stepTriggerDeg = 6.0f;
        public float stepTimeSec = 0.35f;
        public float maxStepLengthM = 0.45f;
        public float simDurationSec = 1.6f;
    }

    public struct BalanceOutcome
    {
        public bool willFall;
        public float fallOnsetTime;
        public float peakPitchDeg;
        public float pitchRateAtOnsetRad;
        public float xcomAtStepM;
        public float[] pitchDeg;
        public float dt;
    }

    /// <summary>
    /// Pure C# biomechanics balance recovery simulator (Hof 2005 XCoM + inverted pendulum).
    /// Sanity reference: v = 0.9 m/s, severity 0.35 -> recovers with peak ~5-6 deg;
    /// severity 1.0 -> falls at ~0.3 s.
    /// </summary>
    public static class BalanceRecoveryModel
    {
        public static BalanceOutcome Simulate(BalanceSettings s, float forwardSpeed, float severity)
        {
            if (s == null) s = new BalanceSettings();

            const float dt = 1f / 120f;
            float L = Mathf.Max(0.25f, s.comHeightM);
            float g = Mathf.Max(0.1f, s.g);
            float w0 = Mathf.Sqrt(g / L);

            float theta = 0f;
            float thetaDot = severity * Mathf.Max(forwardSpeed, 0.6f) / L * 1.6f;
            float kp = s.kp;
            bool stepped = false;
            float aMax = s.maxRecoveryTorqueNm / Mathf.Max(1f, s.bodyMassKg * L * L);

            float criticalRad = s.criticalPitchDeg * Mathf.Deg2Rad;
            float stepTriggerRad = s.stepTriggerDeg * Mathf.Deg2Rad;

            var samples = new List<float>(Mathf.CeilToInt(s.simDurationSec / dt) + 2);
            bool willFall = false;
            float fallOnsetTime = 0f;
            float peakPitchDeg = 0f;
            float pitchRateAtOnsetRad = 0f;
            float xcomAtStepM = 0f;

            float t = 0f;
            while (t < s.simDurationSec)
            {
                float corr = Mathf.Clamp(kp * theta + s.kd * thetaDot, -aMax, aMax);
                float alpha = (g / L) * Mathf.Sin(theta) - corr;

                thetaDot += alpha * dt;
                theta += thetaDot * dt;
                t += dt;

                float deg = theta * Mathf.Rad2Deg;
                samples.Add(deg);
                if (Mathf.Abs(deg) > peakPitchDeg)
                {
                    peakPitchDeg = Mathf.Abs(deg);
                }

                if (!stepped && t >= s.stepTimeSec && theta >= stepTriggerRad)
                {
                    float xcom = L * Mathf.Sin(theta) + L * thetaDot * Mathf.Cos(theta) / w0;
                    xcomAtStepM = xcom;
                    if (xcom <= s.maxStepLengthM)
                    {
                        stepped = true;
                        thetaDot *= 0.25f;
                        kp *= 2f;
                    }
                    else
                    {
                        willFall = true;
                        fallOnsetTime = t;
                        pitchRateAtOnsetRad = thetaDot;
                        break;
                    }
                }

                if (theta >= criticalRad)
                {
                    willFall = true;
                    fallOnsetTime = t;
                    pitchRateAtOnsetRad = thetaDot;
                    break;
                }

                if (t > 0.5f && Mathf.Abs(deg) < 0.5f && Mathf.Abs(thetaDot) < 0.05f)
                {
                    break;
                }
            }

            return new BalanceOutcome
            {
                willFall = willFall,
                fallOnsetTime = fallOnsetTime,
                peakPitchDeg = peakPitchDeg,
                pitchRateAtOnsetRad = pitchRateAtOnsetRad,
                xcomAtStepM = xcomAtStepM,
                pitchDeg = samples.ToArray(),
                dt = dt
            };
        }
    }
}
