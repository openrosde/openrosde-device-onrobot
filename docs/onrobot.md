# OnRobot Grippers

Documentation of the OnRobot device of OpenRoSDE, which packages the [`onrobot`](https://github.com/UOsaka-Harada-Laboratory/onrobot) driver of the Harada Laboratory of Osaka University for the OnRobot RG grippers, with the description of the OnRobot Quick Changer.
On ROS 2, the device holds a driver of its own for the RG2 and the RG6, behind the same service, topics, and action, as [ROS 2 Differences](#-ros-2-differences) describes.

> [!WARNING]
> **On ROS 2, this device is experimental: it has run against a simulated OnRobot Compute Box and in Gazebo, and it has read the state of a real gripper, but it has never moved one.**

## 🔗 External Resources

- OnRobot RG2: [https://onrobot.com/products/rg2](https://onrobot.com/products/rg2)
- OnRobot RG6: [https://onrobot.com/products/rg6](https://onrobot.com/products/rg6)
- OnRobot Quick Changer: [https://onrobot.com/products/quick-changer](https://onrobot.com/products/quick-changer)
- Osaka University Harada Laboratory OnRobot ROS: [https://github.com/UOsaka-Harada-Laboratory/onrobot](https://github.com/UOsaka-Harada-Laboratory/onrobot)
- RoboticsGroup UPatras Gazebo Plugins: [https://github.com/roboticsgroup/roboticsgroup_upatras_gazebo_plugins](https://github.com/roboticsgroup/roboticsgroup_upatras_gazebo_plugins)

## 🔩 Hardware Overview

- **Gripper:** an OnRobot RG2 or RG6 electric parallel gripper, which the `gripper` argument of the launch files selects (`rg2` by default).
- **Gripper controller:** the OnRobot Compute Box, connected to the gripper through the OnRobot Quick Changer and to the Ubuntu development machine through Ethernet.
  It communicates over Modbus TCP on port `502`.
- **Quick changer:** the robot side of the OnRobot Quick Changer (QC-R v3), mounted on the tool flange of the robot, on which the gripper locks.

The `onrobot` submodule also holds the packages of the OnRobot VG10 and VGC10 vacuum grippers, which this device builds on ROS 1 but does not launch yet.

## ⚙️ Configuration

Activate the device in `.env.custom`, or in the template of a setup, beside the other extensions:

```shell
OPENROSDE_ROBOT_EXTENSIONS="openrosde-device-onrobot"
```

Then set the IP address of the OnRobot Compute Box:

```shell
OPENROSDE_ONROBOT_COMPUTE_BOX_IP=<compute-box-ip>
```

`docker/docker-compose-onrobot.yaml` passes it to the container, and `onrobot_rg_control_default_realworld.launch`, or its `.launch.xml` on ROS 2, reads it, or uses the factory address `192.168.1.1` when it is not set.
The `ip` argument of the launch file still overrides it for one launch.

## 🌐 Network Configuration

The OnRobot Compute Box broadcasts no host name, so it is reached at a fixed IP address.
Its factory address is `192.168.1.1`.

> [!NOTE]
> To give the Compute Box an address on the network of the robot, connect to it directly through Ethernet and open its web interface at `http://192.168.1.1`.
> The default username is `admin` and the default password is `OnRobot`.
> A factory reset brings the address back to `192.168.1.1`.

## 🦾 Real Gripper

To start the driver of the OnRobot RG2 through the Compute Box:

```shell
roslaunch openrosde_onrobot_launch onrobot_rg_control_default_realworld.launch
```

On ROS 2, `ros2 launch openrosde_onrobot_launch onrobot_rg_control_default_realworld.launch.xml` starts it, as every launch file below ends with `.launch.xml` there.

Add `gripper:=rg6` for an OnRobot RG6.
The driver publishes the status of the gripper on `/OnRobotRGInput` and serves the `/onrobot_rg/set_command` service, which takes `o` to open, `c` to close, `i` and `d` to raise and lower the grip force, or a width in 1/10 millimeters:

```shell
rosservice call /onrobot_rg/set_command "command: 'o'"
ros2 service call /onrobot_rg/set_command openrosde_onrobot_msgs/srv/SetCommand "{command: 'o'}"
```

On ROS 2, the driver also serves `/onrobot_rg/stop`, which stops the fingers where they are, also during a command, and ends the commands that still wait for their turn:

```shell
ros2 service call /onrobot_rg/stop std_srvs/srv/Trigger
```

> [!IMPORTANT]
> Always have the emergency stop button of the robot in your hand while using the gripper.
> In the case of any collision or emergency, press it immediately!

## 🎮 Simulated Gripper

A robot description for Gazebo that holds the gripper, such as one that calls the `onrobot_rg2` macro of `onrobot_rg_description` with its Gazebo transmissions, gets its controllers from:

```shell
roslaunch openrosde_onrobot_launch onrobot_rg_control_default_gazebo.launch
```

It spawns the controllers in `/onrobot_<gripper>` and serves the same `/onrobot_rg/set_command` service as the real gripper, so a client drives both alike, and publishes the status of the simulated one on `/OnRobotRGInput`.
The mimic joints of the fingers need `roboticsgroup_upatras_gazebo_plugins`, which this device builds from its submodule.

On ROS 2, the robot description calls the macro of the gripper, then `onrobot_rg_ros2_control` of `openrosde_onrobot_description` with the same prefix, in place of the transmissions and of the plugins of Gazebo Classic:

```xml
<xacro:include filename="$(find onrobot_rg_description)/urdf/onrobot_rg2_model_macro.xacro"/>
<xacro:include filename="$(find openrosde_onrobot_description)/urdf/onrobot_rg_ros2_control.xacro"/>

<xacro:onrobot_rg2 prefix=""/>
<xacro:onrobot_rg_ros2_control/>
```

`onrobot_rg_standalone.xacro` of the same package shows it whole, with the quick changer.

## 🤏 Gripper Action

To serve a `control_msgs/GripperCommand` action on `/gripper_controller/gripper_action`, over `/onrobot_rg/set_command` of the real or the simulated gripper:

```shell
roslaunch openrosde_onrobot_launch onrobot_rg_gripper_action.launch
```

A goal with a position of `0.05` or more opens the gripper, and a smaller one closes it.
The action leaves the `max_effort` of a goal out, so the gripper always grips with its full force, 40 N for an RG2 and 120 N for an RG6.
On ROS 1, the node answers on the `result` and `status` topics of the action, as a client that sends one goal at a time expects, rather than running a full `actionlib` server.
On ROS 2, it is a full action server: a goal ends when the gripper has stopped, and a cancel stops the fingers where they are.

## 🦴 Joint States

The real gripper publishes no joint state, so its fingers stay still in RViz without:

```shell
roslaunch openrosde_onrobot_launch onrobot_rg_joint_states.launch
```

It turns the width of `/OnRobotRGInput` into the angles of the six finger joints on `/joint_states`, and keeps the angles of the last width for the joints that no other node publishes while no status arrives.
Until a first status arrives, it publishes zero positions for these joints.
Pass `prefix:=<prefix>` when the gripper macro got a prefix, and `gripper:=rg6` for an OnRobot RG6.

## 🕹️ Joystick Button

To toggle the gripper between open and closed with a button of any `sensor_msgs/Joy` device, such as Button 1 of a 3Dconnexion SpaceMouse:

```shell
roslaunch openrosde_onrobot_launch onrobot_rg_joy_button.launch joy_topic:=/spacenav/joy
```

`joy_topic` defaults to `/joy`, and `gripper_button_index` to `1`, so the device depends on no input device, and the setup names the topic of its own.
A press flips the real state of the gripper, which its status tells, whatever moved it last, and a gripper that holds an object counts as closed.

## 🔌 Quick Changer Description

`openrosde_onrobot_description` defines the macro `onrobot_qc_r_v3` of the robot side of the OnRobot Quick Changer (QC-R v3), with the links `qc_robot_mount`, `qc_body`, and `qc_tool_mount`, where the gripper mounts 13.6 mm above the robot side:

```xml
<xacro:include filename="$(find openrosde_onrobot_description)/urdf/onrobot_quick_changer_qc-r_v3.xacro"/>

<xacro:onrobot_qc_r_v3 parent="tool0">
  <origin xyz="0 0 0" rpy="0 0 0"/>
</xacro:onrobot_qc_r_v3>
```

- `prefix` starts every name, `qc_` by default.
- The body is drawn as a cylinder of the size of the quick changer, 71 mm across and 13.6 mm thick, since this repository ships no mesh of it.
- `visual_mesh` and `collision_mesh` take the URIs of meshes that replace the cylinder, such as meshes that a setup holds, and change nothing else.

See the README of [`openrosde_onrobot_description`](../ros1/onrobot_catkin_ws/src/openrosde_onrobot_description/README.md) for every parameter.

## 🔀 ROS 2 Differences

The services `/onrobot_rg/set_command` and `/onrobot_rg/restart_power`, the topic `/OnRobotRGInput`, the action `/gripper_controller/gripper_action`, and the arguments of the launch files keep their names.
These change:

| Item                           | ROS 1                                                       | ROS 2                                                                                 |
| ------------------------------ | ----------------------------------------------------------- | ------------------------------------------------------------------------------------- |
| Type of the service            | `onrobot_rg_control/SetCommand`                             | `openrosde_onrobot_msgs/srv/SetCommand`, with the same fields                         |
| Answer of the service          | After one second, with no result                            | When the gripper has stopped, with whether it took the command and where it stopped   |
| Type of `/OnRobotRGInput`      | `onrobot_rg_control/OnRobotRGInput`, with `gWDF` and `gSTA` | `openrosde_onrobot_msgs/msg/GripperStatus`, with `width`, `busy`, and `grip_detected` |
| Topic `/OnRobotRGOutput`       | Command registers of the gripper                            | None, since the service holds every command                                           |
| Stop during a command          | None                                                        | `/onrobot_rg/stop`, and a cancel of the action                                        |
| Controller in Gazebo           | `/onrobot_<gripper>/joint_position_controller`              | `onrobot_<gripper>_trajectory_controller`, in the controller manager of the robot     |
| Commands `i` and `d` in Gazebo | Widen and narrow the gripper                                | No effect, since the simulation has no grip force                                     |
| `dummy:=true`                  | A status of zeros                                           | A gripper that reaches every width at once                                            |

The driver of ROS 2 refuses a command while a safety switch of the gripper holds it, and says so.

OnRobot publishes a ROS 2 driver at [https://github.com/OnRobot/onrobot-ros2](https://github.com/OnRobot/onrobot-ros2), which this device does not use, since it needs a closed library that exists for Ubuntu 24.04 on AMD64 alone.

## 🩹 Submodule Patches

`0001-fix-duplicate-world.patch` and `0002-fix-rg6-world.patch` in `patches/ros1/onrobot_catkin_ws/src/onrobot/` comment out the `world` link of `onrobot_rg2.xacro` and of `onrobot_rg6.xacro` and its joint, which would duplicate the `world` link of the robot that carries the gripper.
`bash ./scripts/update-git-submodules.bash` of OpenRoSDE applies them to the `onrobot` submodule of this device.
The packages of ROS 2 install the meshes and the descriptions of the same submodule, so run it on both.

## 📋 Launch Files Reference

The launch files of the device are in the package `openrosde_onrobot_launch`, and end with `.launch.xml` on ROS 2:

| Launch File | Description |
| --- | --- |
| `onrobot_rg_control_default_realworld.launch` | OnRobot RG2 or RG6 through the Compute Box over Modbus TCP |
| `onrobot_rg_control_default_gazebo.launch` | OnRobot RG2 or RG6 in Gazebo, behind the same service |
| `onrobot_rg_gripper_action.launch` | `control_msgs/GripperCommand` action over the service of the gripper |
| `onrobot_rg_joint_states.launch` | Joint states of the fingers from the status of the gripper |
| `onrobot_rg_joy_button.launch` | Button of a `sensor_msgs/Joy` device that toggles the gripper |

A device ships no `tmux` panes, so the setup that activates it starts these launch files from its own panes.
