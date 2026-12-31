#!/usr/bin/env python3

"""Check an OnRobot RG gripper in Gazebo on ROS 2, which 'ci/onrobot_rg_gazebo_check.launch.xml' starts, in a container without network.

It opens and closes the gripper and sets a width through the service of the real one, then checks after each command:
- that the service answers once the fingers have stopped,
- that the status holds the width of the command,
- that the fingers are symmetric, and farther apart the larger the width is,
- and that a stop during a command leaves the fingers between the two widths.

Usage: check-ros2-gazebo.py <gripper> [timeout]

<gripper>: Gripper that the simulation holds, 'rg2' or 'rg6'.
[timeout]: Seconds that the simulation may take to start.
           Default value is '60'.
"""

import sys
import time

import rclpy
from openrosde_onrobot_msgs.msg import GripperStatus
from openrosde_onrobot_msgs.srv import SetCommand
from sensor_msgs.msg import JointState
from std_srvs.srv import Trigger

MAX_WIDTHS = {"rg2": 1100, "rg6": 1600}

# Joints of the fingers that follow 'finger_joint', with the multiplier of each one.
MIMIC_JOINTS = {
    "right_outer_knuckle_joint": -1.0,
    "left_inner_knuckle_joint": -1.0,
    "right_inner_knuckle_joint": -1.0,
    "left_inner_finger_joint": 1.0,
    "right_inner_finger_joint": 1.0,
}


class GazeboCheck:
    def __init__(self, max_width):
        self.max_width = max_width
        self.node = rclpy.create_node("onrobot_gazebo_check")
        self.status = None
        self.positions = {}
        self.node.create_subscription(GripperStatus, "/OnRobotRGInput", lambda message: setattr(self, "status", message), 10)
        self.node.create_subscription(JointState, "/joint_states", lambda message: self.positions.update(zip(message.name, message.position)), 10)
        self.command_client = self.node.create_client(SetCommand, "/onrobot_rg/set_command")
        self.stop_client = self.node.create_client(Trigger, "/onrobot_rg/stop")

    def wait(self, condition, seconds):
        end = time.monotonic() + seconds
        while not condition():
            if time.monotonic() > end:
                return False
            rclpy.spin_once(self.node, timeout_sec=0.05)
        return True

    def run(self, timeout):
        # The launch file opens the gripper once its controller runs.
        if not self.command_client.wait_for_service(timeout_sec=timeout) or not self.wait(lambda: self.status is not None and self.status.width >= self.max_width - 10, timeout):
            return "the gripper does not open at start, with the status %s" % self.status

        angles = {}
        # Repeat the motions, since a joint that Gazebo stops at its limit stays there from then on.
        for command, width in (("c", 0), ("o", self.max_width), (str(self.max_width // 2), self.max_width // 2)) * 3 + (("c", 0),):
            future = self.command_client.call_async(SetCommand.Request(command=command))
            if not self.wait(future.done, 20.0) or not future.result().success:
                return "the command '%s' answered %s" % (command, future.result())
            self.wait(lambda: False, 0.3)
            if abs(self.status.width - width) > 10 or self.status.busy or self.status.grip_detected:
                return "the command '%s' left the status %s" % (command, self.status)
            angles[width] = self.positions["finger_joint"]
            for name, multiplier in MIMIC_JOINTS.items():
                if abs(self.positions[name] - multiplier * angles[width]) > 0.02:
                    return "the joint '%s' is at %.3f while 'finger_joint' is at %.3f" % (name, self.positions[name], angles[width])
        if not angles[self.max_width] < angles[self.max_width // 2] < angles[0]:
            return "the angles of the widths are %s" % angles

        # The last command closed the gripper, so open it and stop it on the way.
        future = self.command_client.call_async(SetCommand.Request(command="o"))
        self.wait(lambda: self.status.width > self.max_width // 4, 5.0)
        stop = self.stop_client.call_async(Trigger.Request())
        if not self.wait(lambda: future.done() and stop.done(), 20.0) or not stop.result().success or future.result().success:
            return "a stop during a command answered %s, and the command %s" % (stop.result(), future.result())
        self.wait(lambda: False, 0.5)
        if not self.max_width // 4 < self.status.width < self.max_width * 0.9 or self.status.busy:
            return "a stop during a command left the status %s" % self.status
        print("The gripper closed, opened, and stopped halfway in Gazebo, with every finger joint in step, and stopped during a command.")
        return None


def main():
    rclpy.init()
    failure = GazeboCheck(MAX_WIDTHS[sys.argv[1]]).run(float(sys.argv[2]) if len(sys.argv) > 2 else 60.0)
    if failure is not None:
        print("Error: The gripper '%s' fails in Gazebo: %s." % (sys.argv[1], failure))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
