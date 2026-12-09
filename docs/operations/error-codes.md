# Robot error codes

The **Errors** button beside Halt and E-stop shows service lights, the saved
preflight and its timestamp, and the original error messages. Run a fresh
preflight from this panel after reconnecting hardware. Service health and
motion readiness have separate checks.

Expand **Journal** on a failed or degraded unit in the local dashboard. The
CLI reports the service checks through `./services status`. For full history,
use `journalctl --user -u <unit> -b`. Diagnostics retains device inventory,
fault recovery, and audit export.

## Codes emitted today

| Code | What the suite observed |
| --- | --- |
| `serial_port_unavailable` | The serial-port preflight check flagged a problem. Read the check message for the device and cause. |
| `motor_bus_check_failed` | The preflight motor check reported a failure, warning, or blocking skip. |
| `motor_voltage_check_failed`, `motor_temperature_check_failed` | Preflight found a voltage or temperature issue, or could not obtain the corresponding readings. |
| `actuator_firmware_check_failed`, `motor_calibration_check_failed` | Preflight flagged the firmware or calibration check. The detailed result identifies the condition. |
| `startup_self_test_failed` | Another preflight check reported a failure, warning, or blocking skip. |
| `camera_stall` | A required camera reported a frame timeout. The log identifies the camera. |
| `camera_feed_unavailable` | A required camera has no fresh frames. The relay message gives any known cause. |
| `mcap_recorder_unavailable` | The recorder returned an error or reported that it is unavailable. |
| `service_failed`, `service_offline`, `service_transition`, `service_status_unavailable` | Systemd reported failure, a stopped or missing unit, a transition, or an unavailable service state. |
| `motor_api_unavailable` | The motor service is active but the real motor API is unavailable. |
| `software_estop_latched`, `torque_off_unconfirmed` | The suite reports a software stop latch or could not confirm torque off. |
| `runtime_fault`, `safety_action_alert`, `robot_audit_error` | The runtime, safety interface, or recorded audit reported an error. The accompanying message identifies what happened. |

## Reserved taxonomy

The following identifiers and numbering come from the operator’s robot fault catalog. Add a code to the live log when a detector can establish its condition. Keep the identifier stable and include the component, observed value or error, and the timestamp when available. A failed read cannot establish voltage, temperature, firmware integrity, or an encoder mismatch. `estop_triggered` refers to a physical E-stop signal and requires hardware evidence.

| Numbers | Area | Reserved identifiers in order |
| --- | --- | --- |
| 1–20 | Actuators and joints | `motor_communication_fault`, `motor_over_temperature`, `motor_over_current`, `motor_under_voltage`, `motor_over_voltage`, `motor_driver_fault`, `motor_phase_imbalance`, `motor_calibration_missing`, `motor_stall_detected`, `encoder_read_error`, `encoder_mismatch`, `encoder_index_not_found`, `joint_limit_exceeded`, `joint_velocity_limit_exceeded`, `joint_torque_limit_exceeded`, `following_error_exceeded`, `brake_release_failed`, `brake_engage_fault`, `gearbox_backlash_warning`, `actuator_firmware_mismatch` |
| 21–38 | Vision and perception | `camera_stall` (active), `camera_frame_out_of_sync`, `camera_frame_drop`, `camera_device_disconnected`, `camera_exposure_saturated`, `camera_calibration_invalid`, `depth_confidence_low`, `depth_emitter_fault`, `lidar_pointcloud_timeout`, `lidar_motor_speed_unstable`, `lidar_window_occluded`, `imu_sync_drift`, `imu_gyro_saturation`, `imu_bias_uncalibrated`, `odometry_covariance_high`, `slam_tracking_lost`, `tf_lookup_timeout`, `perception_model_timeout` |
| 39–55 | Control and manipulation | `control_loop_overrun`, `ik_solver_failed`, `kinematics_singularity`, `trajectory_discontinuity`, `trajectory_execution_aborted`, `self_collision_imminent`, `workspace_boundary_violated`, `gripper_communication_fault`, `gripper_grasp_slip_detected`, `gripper_stroke_calibration_error`, `force_torque_sensor_overload`, `force_torque_tare_failed`, `balance_controller_diverged`, `foot_contact_slip_detected`, `gait_transition_rejected`, `policy_inference_timeout`, `action_chunk_buffer_underflow` |
| 56–72 | Teleoperation and networking | `teleop_latency_high`, `teleop_packet_loss`, `teleop_session_disconnected`, `teleop_operator_deadman_released`, `teleop_scaling_mismatch`, `fieldbus_sync_lost`, `ethercat_slave_offline`, `ethercat_working_counter_error`, `can_bus_off`, `can_tx_buffer_overflow`, `gateway_module_timeout`, `ptp_clock_unsynchronized`, `ntp_drift_warning`, `dds_discovery_timeout`, `ros_node_heartbeat_lost`, `wifi_signal_degraded`, `telemetry_uplink_congested` |
| 73–86 | Power and thermal | `estop_triggered`, `sto_circuit_open`, `watchdog_timeout`, `battery_low_warning`, `battery_low_critical`, `bms_communication_fault`, `bms_cell_imbalance`, `bms_over_temperature`, `bms_under_temperature`, `power_rail_brownout`, `power_rail_overcurrent`, `charger_dock_handshake_failed`, `compute_cpu_thermal_throttle`, `compute_gpu_thermal_throttle` |
| 87–100 | System and storage | `disk_space_critical`, `disk_write_latency_high`, `memory_oom_warning`, `swap_thrashing_detected`, `rt_kernel_preempt_latency_high`, `usb_controller_bandwidth_exceeded`, `serial_port_permission_or_lock`, `config_schema_validation_failed`, `urdf_joint_mismatch`, `firmware_crc_corrupted`, `log_recorder_stalled`, `safety_zone_lidar_fault`, `chassis_tilt_limit_exceeded`, `startup_self_test_failed` (active) |
