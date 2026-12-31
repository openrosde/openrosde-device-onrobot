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

[Unreleased]: https://github.com/openrosde/openrosde-device-onrobot/commits/dev
