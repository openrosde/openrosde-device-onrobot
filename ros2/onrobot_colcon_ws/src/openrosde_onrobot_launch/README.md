# openrosde_onrobot_launch

The `openrosde_onrobot_launch` package provides the launch files and the nodes of the OnRobot RG grippers (RG2 and RG6) in OpenRoSDE on ROS 2, with a driver of its own.
It stands beside the package of the same name in `ros1/onrobot_catkin_ws/` for ROS 1, and [OnRobot Grippers](../../../../docs/onrobot.md#-ros-2-differences) lists the names that change.

- Maintainer: Lotfi El Hafi ([lotfi@coarobo.com](mailto:lotfi@coarobo.com)).
- Author: Lotfi El Hafi ([lotfi@coarobo.com](mailto:lotfi@coarobo.com)).
- License: [Apache License 2.0](../../../../LICENSE).

## Launch Files

| Launch File                                       | Description                                                                          |
| ------------------------------------------------- | ------------------------------------------------------------------------------------ |
| `onrobot_rg_control_default_realworld.launch.xml` | Driver of the real gripper over Modbus TCP, or of a simulated one with `dummy:=true` |
| `onrobot_rg_control_default_gazebo.launch.xml`    | Controller of the gripper in Gazebo, and the same driver over it                     |
| `onrobot_rg_gripper_action.launch.xml`            | `control_msgs/action/GripperCommand` action on `/gripper_controller/gripper_action`  |
| `onrobot_rg_joint_states.launch.xml`              | Joint states of the fingers on `/joint_states`, from the status of the gripper       |
| `onrobot_rg_joy_button.launch.xml`                | Button of a `sensor_msgs/msg/Joy` device that toggles the gripper                    |

Every launch file except the action takes `gripper:=rg2` or `gripper:=rg6`, and `ros2 launch <file> --show-args` lists the other arguments.

## Driver Node

`onrobot_rg_driver.py` publishes `openrosde_onrobot_msgs/msg/GripperStatus` on `/OnRobotRGInput` ten times per second, and serves:

- `/onrobot_rg/set_command`, which takes `o` to open, `c` to close, `i` and `d` to raise and lower the grip force by 2.5 N, or a width in 1/10 millimeters.
- `/onrobot_rg/stop`, which stops the fingers where they are, and ends every command that still waits for its turn.
- `/onrobot_rg/restart_power`, which restarts the power of the gripper after a safety switch stopped it.

The answer of `/onrobot_rg/set_command` comes once the gripper has stopped, and says whether it holds an object.
Commands run one after the other, and the driver refuses more than four at once.
The parameter `backend` selects what moves the fingers:

| Backend       | Moves                                                                                                                                 |
| ------------- | ------------------------------------------------------------------------------------------------------------------------------------- |
| `compute_box` | The real gripper, through the OnRobot Compute Box at `ip` and `port`, which it tries again every two seconds while it does not answer |
| `simulated`   | No gripper, with a width that goes straight to its target                                                                             |
| `gazebo`      | The `finger_joint` of a gripper in Gazebo, through `onrobot_<gripper>_trajectory_controller`                                          |

The driver sends no command at start to a real gripper, while `onrobot_rg_control_default_gazebo.launch.xml` opens the simulated one with `initial_command`.
The simulated fingers stop 0.03 rad before the limits of their joints, since Gazebo no longer moves a joint that has reached one.
