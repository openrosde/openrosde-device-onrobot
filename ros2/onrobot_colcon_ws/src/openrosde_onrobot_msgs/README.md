# openrosde_onrobot_msgs

The `openrosde_onrobot_msgs` package defines the interfaces of the OnRobot RG grippers in OpenRoSDE on ROS 2.

- Maintainer: Lotfi El Hafi ([lotfi@coarobo.com](mailto:lotfi@coarobo.com)).
- Author: Lotfi El Hafi ([lotfi@coarobo.com](mailto:lotfi@coarobo.com)).
- License: [Apache License 2.0](../../../../LICENSE).

## Interface Files

| Interface           | Description                                                                                             |
| ------------------- | ------------------------------------------------------------------------------------------------------- |
| `msg/GripperStatus` | Widths, motion, grip, and safety switches of the gripper, from the registers of the OnRobot Compute Box |
| `srv/SetCommand`    | Command of the gripper, with the fields of `onrobot_rg_control/SetCommand` of ROS 1                     |

ROS 2 allows only lowercase names of fields, so `GripperStatus` gives `gFOF`, `gGWD`, and `gWDF` of ROS 1 the names `fingertip_offset`, `finger_width`, and `width`, and each bit of `gSTA` a name of its own.
