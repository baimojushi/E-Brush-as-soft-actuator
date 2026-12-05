#pragma once

#include <cstdint>

// Six-axis Mahony attitude filter for the brush pipeline.
//
// 6-axis fusion observes roll and pitch through gravity, but yaw is not
// observable: any gyro zero-rate offset integrates into a slow heading
// ramp. setGyroBiasAuto() enables a stillness-gated online estimator that
// learns that offset and subtracts it. It is a stopgap; a magnetometer is
// required for absolute heading.
class Mahony6 {
 public:
  void reset();
  bool update(float gx_rad_s, float gy_rad_s, float gz_rad_s,
              float ax_g, float ay_g, float az_g,
              float dt_s);
  void quaternion(float& w, float& x, float& y, float& z) const;

  void setGyroBiasAuto(bool enabled);
  void clearGyroBias();
  float bias_x() const { return bias_x_; }
  float bias_y() const { return bias_y_; }
  float bias_z() const { return bias_z_; }
  bool bias_valid() const { return have_bias_; }

 private:
  float q0_ = 1.0f;
  float q1_ = 0.0f;
  float q2_ = 0.0f;
  float q3_ = 0.0f;
  float integral_x_ = 0.0f;
  float integral_y_ = 0.0f;
  float integral_z_ = 0.0f;

  bool bias_auto_ = true;
  float bias_x_ = 0.0f;
  float bias_y_ = 0.0f;
  float bias_z_ = 0.0f;
  bool have_bias_ = false;
  uint32_t still_n_ = 0;
};
