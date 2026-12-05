#include "mahony6.h"
#include <math.h>

namespace {
// A held pen is never perfectly still, so the gate has to tolerate tremor
// while still rejecting real motion. 0.9 deg/s of gyro and 0.05 g of
// gravity error are wide enough for hand tremor, far below intentional
// rotation.
constexpr float kStillGyroRadS = 0.0157f;   // ~0.9 deg/s
constexpr float kStillAccelG = 0.05f;       // |‖a‖ - 1 g|
constexpr uint32_t kStillMinSamples = 100;  // 0.5 s at 200 Hz
constexpr float kBiasAlpha = 0.0078125f;    // 1/128, ~1 s convergence
}  // namespace

void Mahony6::reset() {
  q0_ = 1.0f; q1_ = q2_ = q3_ = 0.0f;
  integral_x_ = integral_y_ = integral_z_ = 0.0f;
  still_n_ = 0;
}

void Mahony6::setGyroBiasAuto(bool enabled) {
  bias_auto_ = enabled;
  if (!enabled) clearGyroBias();
}

void Mahony6::clearGyroBias() {
  bias_x_ = bias_y_ = bias_z_ = 0.0f;
  have_bias_ = false;
  still_n_ = 0;
}

bool Mahony6::update(float gx, float gy, float gz,
                     float ax, float ay, float az,
                     float dt) {
  if (!(dt > 0.0002f && dt < 0.05f)) return false;

  const float an2 = ax * ax + ay * ay + az * az;
  if (an2 < 1e-8f) return false;

  const float an = sqrtf(an2);
  const float gnorm = sqrtf(gx * gx + gy * gy + gz * gz);

  // Learn the gyro zero-rate offset while the sensor is held still. The
  // estimate freezes as soon as real motion starts, so a moving pen never
  // contaminates it.
  if (bias_auto_) {
    if (fabsf(an - 1.0f) < kStillAccelG && gnorm < kStillGyroRadS) {
      if (still_n_ < kStillMinSamples) {
        ++still_n_;
      } else {
        bias_x_ += kBiasAlpha * (gx - bias_x_);
        bias_y_ += kBiasAlpha * (gy - bias_y_);
        bias_z_ += kBiasAlpha * (gz - bias_z_);
        have_bias_ = true;
      }
    } else {
      still_n_ = 0;
    }
  }

  if (have_bias_) {
    gx -= bias_x_;
    gy -= bias_y_;
    gz -= bias_z_;
  }

  const float inv_an = 1.0f / an;
  ax *= inv_an; ay *= inv_an; az *= inv_an;

  // 由当前四元数估计重力方向
  const float vx = 2.0f * (q1_ * q3_ - q0_ * q2_);
  const float vy = 2.0f * (q0_ * q1_ + q2_ * q3_);
  const float vz = q0_ * q0_ - q1_ * q1_ - q2_ * q2_ + q3_ * q3_;

  // 测量重力与估计重力的叉乘误差
  const float ex = ay * vz - az * vy;
  const float ey = az * vx - ax * vz;
  const float ez = ax * vy - ay * vx;

  // 对毛笔动态，积分项关闭以避免长时间线加速度造成积分偏置。
  constexpr float Kp = 1.8f;
  gx += Kp * ex;
  gy += Kp * ey;
  gz += Kp * ez;

  const float half_dt = 0.5f * dt;
  const float qa = q0_, qb = q1_, qc = q2_, qd = q3_;

  q0_ += (-qb * gx - qc * gy - qd * gz) * half_dt;
  q1_ += ( qa * gx + qc * gz - qd * gy) * half_dt;
  q2_ += ( qa * gy - qb * gz + qd * gx) * half_dt;
  q3_ += ( qa * gz + qb * gy - qc * gx) * half_dt;

  const float qn2 = q0_ * q0_ + q1_ * q1_ + q2_ * q2_ + q3_ * q3_;
  if (qn2 < 1e-8f) {
    reset();
    return false;
  }
  const float inv_qn = 1.0f / sqrtf(qn2);
  q0_ *= inv_qn; q1_ *= inv_qn; q2_ *= inv_qn; q3_ *= inv_qn;
  return true;
}

void Mahony6::quaternion(float& w, float& x, float& y, float& z) const {
  w = q0_; x = q1_; y = q2_; z = q3_;
}