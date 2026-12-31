# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/2.0.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- The OnRobot RG2 and RG6 grippers run on ROS 2 Lyrical, with a driver that stops the fingers on a stop or a cancel and never runs a late command, and stay experimental there, since nobody has moved a real gripper with it (#7).
- On ROS 1, the button toggles the gripper from its real state (#7).

### Changed

- **Breaking:** The parts for ROS 1 end with `ros1`, beside those for ROS 2, which end with `ros2` (#7).
  Migration: update the core and this repository together, and name the parts by their new names in a setup of your own.

### Fixed

- The RG6 loads on a robot, where its description declared the link `world` twice (#7).
- In Gazebo on ROS 1, `o` opens the gripper and `c` closes it (#7).
- On ROS 1, the action of the gripper reports the outcome of a goal on the real gripper, where it reported every goal as failed (#7).

## [3.1.0] - 2026-12-31

The first version of the OnRobot grippers in their own repository.
It goes with the core 3.1 of OpenRoSDE.
On the real gripper, the action reports every goal as failed, which the next version corrects.

### Added

- The OnRobot RG2 and RG6 grippers run on ROS 1 Noetic through the OnRobot Compute Box, with a `control_msgs/GripperCommand` action and the description of the Quick Changer.

[Unreleased]: https://github.com/openrosde/openrosde-device-onrobot/compare/v3.1.0...dev
[3.1.0]: https://github.com/openrosde/openrosde-device-onrobot/releases/tag/v3.1.0
