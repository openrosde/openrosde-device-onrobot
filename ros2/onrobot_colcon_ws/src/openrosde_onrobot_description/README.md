# openrosde_onrobot_description

The `openrosde_onrobot_description` package describes the OnRobot equipment that mounts an OnRobot gripper on a robot, and how the fingers move in Gazebo, for OpenRoSDE on ROS 2.

- Maintainer: Lotfi El Hafi ([lotfi@coarobo.com](mailto:lotfi@coarobo.com)).
- Author: Lotfi El Hafi ([lotfi@coarobo.com](mailto:lotfi@coarobo.com)).
- License: [Apache License 2.0](../../../../LICENSE).

## Robot Descriptions

| File                                       | Description                                                                                                                                                                      |
| ------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `urdf/onrobot_quick_changer_qc-r_v3.xacro` | The OnRobot Quick Changer, installed from the [package of ROS 1](../../../../ros1/onrobot_catkin_ws/src/openrosde_onrobot_description/README.md), which describes its parameters |
| `urdf/onrobot_rg_ros2_control.xacro`       | The macro `onrobot_rg_ros2_control`, the `ros2_control` part of an RG2 or an RG6 in Gazebo or on the mock hardware of `ros2_control`                                             |
| `urdf/onrobot_rg_standalone.xacro`         | An RG2 or an RG6 on the quick changer, alone and fixed to `world`, to view it or to simulate it                                                                                  |

Parameters of `onrobot_rg_ros2_control`:

- `prefix`: Prefix of the joints, as given to the macro of the gripper. Defaults to empty.
- `hardware`: Plugin that moves the joints. Defaults to `gz_ros2_control/GazeboSimSystem`, and `mock_components/GenericSystem` needs no simulation.
- `initial_position`: Angle of `finger_joint` at start, in radians. Defaults to `0.0`.
